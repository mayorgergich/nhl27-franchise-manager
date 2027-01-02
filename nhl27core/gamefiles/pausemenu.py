"""The logos of the pause menu: the script behind its score panel asks the game which logo goes with the jersey a team wears.

The game's script always shows the club's own logo. Two questions the game answers anyway, which jerseys were picked for this match and which
score clock logo every jersey has, give the right one; without an answer, or online, the club's logo stays. The file keeps its length: the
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
    self.mWornStep = 0
    if self.mIsOnlineMode then return end
    local ask = {
        RequestMode = "Parallel", ResponseFormat = "MapByUniqueId",
        RequestList = {
            { URN = "nhl:game-setup:select-teams:info:get:01.00.00", Input = { PreferTopPlayerAsMascot = false }, ID = "worn_teams" },
            { URN = "nhl:score-clock:logo-background:by-jersey:get:01.00.00", Input = { noinput = {} }, ID = "worn_logos" }
        }
    }
    self.mHubMenuServiceAdapter:RequestService(ask, function(success, output) self:_KeepWornLogos(output) end)
end

function HubMenuService:_KeepWornLogos(output)
    local all = output and output.ResponseAsMapByUniqueId or {}
    local teams = all.worn_teams and all.worn_teams.Output
    local logos = all.worn_logos and all.worn_logos.Output
    self.mWornStep = 1
    if not (teams and teams.GameSetup and teams.Teams) then return end
    self.mWornStep = 2
    if not (logos and logos.LogoBackgroundByJerseyList) then return end
    self.mWornStep = 3
    local setup, worn = teams.GameSetup, {}
    for _, side in ipairs({ "Home", "Away" }) do
        local teamId, jerseyId, place = setup[side .. "TeamId"], setup[side .. "JerseyId"], nil
        for _, team in ipairs(teams.Teams) do
            if team.TeamId == teamId then
                for _, jersey in ipairs(team.Jerseys or {}) do
                    if jersey.JerseyId == jerseyId then place = jersey.JerseyIndex end
                end
            end
        end
        if place ~= nil then
            self.mWornStep = math.max(self.mWornStep, 4)
            for _, row in ipairs(logos.LogoBackgroundByJerseyList) do
                if row.TeamId == teamId and row.JerseyIndex == place and (row.LogoAssetId or 0) > 0 then
                    worn[side] = { team = teamId, logo = row.LogoAssetId }
                    self.mWornStep = 5
                end
            end
        end
    end
    self.mWornLogos = worn
    if self.mWornLate and self.mHubMenuServiceAdapter ~= nil then
        self.mWornLate = false
        self.mHubMenuServiceAdapter:ClearDataSource("GameStatsDataSource")
        self.mHubMenuServiceAdapter:RefreshDataSource("GameStatsDataSource")
    end
end

function HubMenuService:_WornLogo(side, team)
    if self.mWornLogos == nil then self.mWornLate = true end
    local worn = self.mWornLogos and self.mWornLogos[side]
    return worn and worn.team == team.TeamId and worn.logo or team.TeamAssetId
end

"""
START = "    o.mHubMenuServiceAdapter = VMAdapter:new(o,HubMenuServiceInit)\n"
PANEL = "function HubMenuService:_GetGameStatsData(payload)\n"
LOGO = re.compile(r"(\bid\s*= )payload\.teamPerformance\.Teams\.(Home|Away)Team\.TeamAssetId,")
DEBUG = re.compile(r"[ \t]*if not EA_FINAL then\n(?:[ \t]*(?:print\(.*\)|self\.api\(\"DebugPrint\"\)\.PrintTable\(.*\))\n)+[ \t]*end\n")
NOTE = re.compile(r"(?m)^[ \t]*--(?!\[).*\n")


def changed(script: bytes, tell: bool = False) -> bytes:
    """The script with the worn jerseys' logos, as long as before. tell: a number behind a team's short name says how far it came (for a test match)."""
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
        new, n = re.subn(r"(\bname\s*= payload\.teamPerformance\.Teams\.(?:Home|Away)Team\.AbbrName),", r'\1 .. " " .. tostring(self.mWornStep),', new)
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
