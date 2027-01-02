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
    self.mWorn, self.mWornRows = {}, {}
    if self.mIsOnlineMode then return end
    local steps, contexts = {}, { "Gameplay", "Exhibition", "League" }
    for _, context in ipairs(contexts) do
        table.insert(steps, { urn = "nhl-data:game-setup:identifiers:info:get:01.00.00", name = "WORN " .. context, context = context, keep = self._KeepWornJerseys })
    end
    for _, context in ipairs(contexts) do
        table.insert(steps, { urn = "nhl-data:jersey:bio:info:get:01.00.00", name = "LOGO " .. context, context = context, jerseys = true, keep = self._KeepWornLogos })
    end
    table.insert(steps, { urn = "nhl:score-clock:logo-background:by-jersey:get:01.00.00", name = "LIST", keep = self._KeepWornList })
    self:_AskWorn(steps, 1)
end

function HubMenuService:_AskWorn(steps, place)
    local step, worn = steps[place], self.mWorn
    if self.mHubMenuServiceAdapter == nil then return end
    if step == nil then
        self.mWornLogos = { Home = worn.HomeLogo, Away = worn.AwayLogo }
        if self.mWornLate then
            self.mWornLate = false
            self.mHubMenuServiceAdapter:ClearDataSource("GameStatsDataSource")
            self.mHubMenuServiceAdapter:RefreshDataSource("GameStatsDataSource")
        end
        return
    end
    local function told(home, away)
        table.insert(self.mWornRows, { step.name, tostring(home), tostring(away) })
        self:_AskWorn(steps, place + 1)
    end
    local input = { Context = step.context }
    if step.jerseys then
        if worn.HomeJersey == nil then return told("-", "-") end
        input.JerseyIdList = { worn.HomeJersey, worn.AwayJersey }
    elseif step.context == nil then
        input = { noinput = {} }
    end
    local ask = { RequestMode = "Parallel", ResponseFormat = "MapByUniqueId", RequestList = { { URN = step.urn, Input = input, ID = "worn" } } }
    self.mHubMenuServiceAdapter:RequestService(ask, function(success, output)
        local all = output and output.ResponseAsMapByUniqueId
        local got = all and all.worn and all.worn.Output
        if got == nil then return told("none", "none") end
        told(step.keep(self, got, "Home"), step.keep(self, got, "Away"))
    end, function(errorCode)
        told("x" .. tostring(errorCode), "x")
        return true
    end)
end

function HubMenuService:_KeepWornJerseys(got, side)
    local id = got[side .. "JerseyId"]
    if got.HomeJerseyId and got.AwayJerseyId and (self.mWorn[side .. "Jersey"] == nil) then
        self.mWorn[side .. "Jersey"] = id
    end
    return tostring(got[side .. "TeamId"]) .. ":" .. tostring(id)
end

function HubMenuService:_KeepWornLogo(side, logo)
    if (logo or 0) > 0 and self.mWorn[side .. "Logo"] == nil then self.mWorn[side .. "Logo"] = logo end
end

function HubMenuService:_KeepWornLogos(got, side)
    for _, jersey in ipairs(got.JerseyBioList or {}) do
        if jersey.JerseyId == self.mWorn[side .. "Jersey"] then
            local bio = jersey.Bio or {}
            self.mWorn[side .. "Team"], self.mWorn[side .. "Index"] = jersey.JerseyTeamId, jersey.JerseyIndex
            self:_KeepWornLogo(side, bio.ScoreClockLogo)
            return tostring(jersey.JerseyTeamId) .. ":" .. tostring(jersey.JerseyIndex) .. ":" .. tostring(bio.ScoreClockLogo)
        end
    end
    return "no " .. tostring(#(got.JerseyBioList or {}))
end

function HubMenuService:_KeepWornList(got, side)
    local list = got.LogoBackgroundByJerseyList or {}
    for _, jersey in ipairs(list) do
        if jersey.TeamId == self.mWorn[side .. "Team"] and jersey.JerseyIndex == self.mWorn[side .. "Index"] then
            self:_KeepWornLogo(side, jersey.LogoAssetId)
            return tostring(jersey.LogoAssetId) .. ":" .. tostring(#list)
        end
    end
    return "no " .. tostring(#list)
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
