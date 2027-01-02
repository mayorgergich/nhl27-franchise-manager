"""The logos of the pause menu: the script behind its score panel asks the game which logo goes with the jersey a team wears.

The game's script always shows the club's own logo. Two questions to the game, which jerseys are worn in this match and which score clock logo
they have, give the right one; without an answer, or online, the club's logo stays. A question the game refuses needs the second function
that says so and returns true: without it the game ends the match with an error page (seen on 2027-01-01).
A jersey's full number is its team's times 100 and its place. In a match the game gives only the place, so the full one comes from the screens
before it (Play Now, else the franchise) and counts only when it is the same jersey. The file keeps its length: the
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
    self.mWornRows = {}
    if self.mIsOnlineMode then return end
    self:_AskWornJerseys("Gameplay", function(now)
        self:_AskWornOf("Exhibition", now, function()
            self:_AskWornOf("League", now, function() self:_HaveWornLogos({}) end)
        end)
    end)
end

function HubMenuService:_AskWorn(urn, input, callback)
    if self.mHubMenuServiceAdapter == nil then return end
    local ask = { RequestMode = "Parallel", ResponseFormat = "MapByUniqueId", RequestList = { { URN = urn, Input = input, ID = "worn" } } }
    self.mHubMenuServiceAdapter:RequestService(ask, function(success, output)
        local all = output and output.ResponseAsMapByUniqueId
        callback(all and all.worn and all.worn.Output or {})
    end, function(errorCode)
        callback({}, errorCode)
        return true
    end)
end

function HubMenuService:_AskWornJerseys(context, callback)
    self:_AskWorn("nhl-data:game-setup:identifiers:info:get:01.00.00", { Context = context }, function(got, errorCode)
        table.insert(self.mWornRows, { "WORN " .. context, tostring(got.HomeTeamId) .. ":" .. tostring(got.HomeJerseyId or errorCode), tostring(got.AwayTeamId) .. ":" .. tostring(got.AwayJerseyId or errorCode) })
        callback(got)
    end)
end

function HubMenuService:_AskWornOf(context, now, nextOne)
    self:_AskWornJerseys(context, function(got)
        for _, side in ipairs({ "Home", "Away" }) do
            local id, short = got[side .. "JerseyId"], now[side .. "JerseyId"]
            if id == nil or short == nil or id % 100 ~= short % 100 then return nextOne() end
            if context == "Exhibition" and got[side .. "TeamId"] ~= now[side .. "TeamId"] then return nextOne() end
        end
        self:_AskWorn("nhl-data:jersey:bio:info:get:01.00.00", { Context = context, JerseyIdList = { got.HomeJerseyId, got.AwayJerseyId } }, function(bios, errorCode)
            local worn, told, found = {}, { "LOGO " .. context, tostring(errorCode), tostring(errorCode) }, false
            for _, jersey in ipairs(bios.JerseyBioList or {}) do
                local logo = jersey.Bio and jersey.Bio.ScoreClockLogo or 0
                for place, side in ipairs({ "Home", "Away" }) do
                    if jersey.JerseyId == got[side .. "JerseyId"] then
                        found, told[place + 1] = true, tostring(jersey.JerseyTeamId) .. ":" .. tostring(jersey.JerseyIndex) .. ":" .. tostring(logo)
                        if logo > 0 then worn[side] = logo end
                    end
                end
            end
            table.insert(self.mWornRows, told)
            if not found then return nextOne() end
            self:_HaveWornLogos(worn)
        end)
    end)
end

function HubMenuService:_HaveWornLogos(worn)
    self.mWornLogos = worn
    if self.mWornLate and self.mHubMenuServiceAdapter ~= nil then
        self.mWornLate = false
        self.mHubMenuServiceAdapter:ClearDataSource("GameStatsDataSource")
        self.mHubMenuServiceAdapter:RefreshDataSource("GameStatsDataSource")
    end
end

function HubMenuService:_WornLogo(side, team)
    if self.mWornLogos == nil then self.mWornLate = true end
    return self.mWornLogos and self.mWornLogos[side] or team.TeamAssetId
end

"""
TELL = """
    for place, row in ipairs(self.mWornRows or {}) do
        if attrList and attrList[place] then attrList[place].attrName, attrList[place].homeText, attrList[place].awayText = row[1], row[2], row[3] end
    end"""
START = "    o.mHubMenuServiceAdapter = VMAdapter:new(o,HubMenuServiceInit)\n"
PANEL = "function HubMenuService:_GetGameStatsData(payload)\n"
LOGO = re.compile(r"(\bid\s*= )payload\.teamPerformance\.Teams\.(Home|Away)Team\.TeamAssetId,")
DEBUG = re.compile(r"[ \t]*if not EA_FINAL then\n(?:[ \t]*(?:print\(.*\)|self\.api\(\"DebugPrint\"\)\.PrintTable\(.*\))\n)+[ \t]*end\n")
NOTE = re.compile(r"(?m)^[ \t]*--(?!\[).*\n")


def changed(script: bytes, tell: bool = False) -> bytes:
    """The script with the worn jerseys' logos, as long as before. tell: the rows of the score panel say what the game answered (for a test match)."""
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
        new, n = re.subn(r"(\n    local output =\n    \{\n        GameStatsData =)", lambda m: TELL + m[1], new)
        if n != 1:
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
