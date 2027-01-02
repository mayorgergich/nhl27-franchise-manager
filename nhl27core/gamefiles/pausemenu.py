"""The logos of the pause menu: the script behind its score panel asks the game which logo goes with the jersey a team wears.

The game's script always shows the club's own logo. Two questions to the game, which jerseys are worn in this match and which score clock logo
they have, give the right one; without an answer, or online, the club's logo stays. A question the game refuses needs the second function
that says so and returns true: without it the game ends the match with an error page (seen on 2027-01-01). The file keeps its length: the
room comes from its notes and debug lines, which the game never runs."""
from __future__ import annotations

import re

from .archive import GameFiles
from .scorebug import ScorebugError, _pieces

NAME = "nhl/ui/features/gameplay/services/hubmenu/hubmenuservice.lua"
CLASS = "HubMenuService"
REFUSED = "the pause menu cannot be changed in this version of the game"

ASK = """    o:_AskWornLogos()
"""
WORN = """
function HubMenuService:_AskWornLogos()
    self.mWornTold = ""
    if self.mIsOnlineMode then return end
    self:_AskWorn("nhl-data:game-setup:identifiers:info:get:01.00.00", {}, { "Gameplay", "Exhibition", "League" }, 1, function(setup)
        if not (setup.HomeJerseyId and setup.AwayJerseyId) then return false end
        self:_AskWorn("nhl-data:jersey:bio:info:get:01.00.00", { JerseyIdList = { setup.HomeJerseyId, setup.AwayJerseyId } }, { "Gameplay", "Exhibition", "League" }, 1, function(bios)
            return self:_KeepWornLogos(setup, bios.JerseyBioList or {})
        end)
        return true
    end)
end

function HubMenuService:_AskWorn(urn, input, contexts, place, callback)
    if contexts[place] == nil or self.mHubMenuServiceAdapter == nil then return end
    local function nextOne(why)
        self.mWornTold = self.mWornTold .. "x" .. tostring(why)
        self:_AskWorn(urn, input, contexts, place + 1, callback)
    end
    input.Context = contexts[place]
    local ask = { RequestMode = "Parallel", ResponseFormat = "MapByUniqueId", RequestList = { { URN = urn, Input = input, ID = "worn" } } }
    self.mHubMenuServiceAdapter:RequestService(ask, function(success, output)
        local all = output and output.ResponseAsMapByUniqueId
        local got = all and all.worn and all.worn.Output
        if not got or not callback(got) then nextOne("-") end
    end, function(errorCode)
        nextOne(errorCode)
        return true
    end)
end

function HubMenuService:_KeepWornLogos(setup, bios)
    local worn, found = {}, false
    for _, jersey in ipairs(bios) do
        local logo = jersey.Bio and jersey.Bio.ScoreClockLogo or 0
        for _, side in ipairs({ "Home", "Away" }) do
            if jersey.JerseyId == setup[side .. "JerseyId"] then
                found = true
                if logo > 0 then worn[side] = logo end
            end
        end
    end
    if not found then return false end
    self.mWornLogos = worn
    self.mWornTold = self.mWornTold .. "=" .. tostring(worn.Home) .. "/" .. tostring(worn.Away)
    if self.mWornLate and self.mHubMenuServiceAdapter ~= nil then
        self.mWornLate = false
        self.mHubMenuServiceAdapter:ClearDataSource("GameStatsDataSource")
        self.mHubMenuServiceAdapter:RefreshDataSource("GameStatsDataSource")
    end
    return true
end

function HubMenuService:_WornLogo(side, team)
    if self.mWornLogos == nil then self.mWornLate = true end
    return self.mWornLogos and self.mWornLogos[side] or team.TeamAssetId
end

"""
START = "    o.mHubMenuServiceAdapter = VMAdapter:new(o,HubMenuServiceInit)\n"
PANEL = "function HubMenuService:_GetGameStatsData(payload)\n"
LOGO = re.compile(r"(\bid\s*= )payload\.teamPerformance\.Teams\.(Home|Away)Team\.TeamAssetId,")
DEBUG = re.compile(r"[ \t]*if not EA_FINAL then\n(?:[ \t]*(?:print\(.*\)|self\.api\(\"DebugPrint\"\)\.PrintTable\(.*\))\n)+[ \t]*end\n")
NOTE = re.compile(r"(?m)^[ \t]*--(?!\[).*\n")


def changed(script: bytes, tell: bool = False) -> bytes:
    """The script with the worn jerseys' logos, as long as before. tell: behind a team's short name the two logos it found, or the errors (for a test match)."""
    try:
        text = script.decode("utf-8")
    except UnicodeDecodeError:
        raise ScorebugError(REFUSED) from None
    end = "\r\n" if "\r\n" in text else "\n"
    text = text.replace("\r\n", "\n")
    if text.count(START) != 1 or text.count(PANEL) != 1 or len(LOGO.findall(text)) != 2 or "--[[" in text or "--[=" in text:
        raise ScorebugError(REFUSED)
    new = LOGO.sub(r'\1self:_WornLogo("\2", payload.teamPerformance.Teams.\2Team),', text)
    new = new.replace(START, START + ASK).replace(PANEL, WORN.lstrip("\n") + PANEL)
    if tell:
        new, n = re.subn(r"(\bname\s*= payload\.teamPerformance\.Teams\.(?:Home|Away)Team\.AbbrName),", r'\1 .. " " .. tostring(self.mWornTold),', new)
        if n != 2:
            raise ScorebugError(REFUSED)
    new = NOTE.sub("", DEBUG.sub("", new)).replace("\n", end)
    left = len(script) - len(new.encode("utf-8"))
    if left < 0:
        raise ScorebugError(REFUSED)
    return (new + " " * left).encode("utf-8")


def plan(g: GameFiles, tell: bool = False) -> tuple[list[tuple[str, int, bytes]], bytes]:
    """(what to write, the script as the game will read it); g: the game's menu files (`scorebug.COLLECTOR`)."""
    if NAME not in g._files:
        raise ScorebugError(REFUSED)
    guid, start, size = g._files[NAME]
    data = changed(g.read(NAME), tell)
    if len(data) != size:
        raise ScorebugError(REFUSED)
    return _pieces(g, guid, start, data), data
