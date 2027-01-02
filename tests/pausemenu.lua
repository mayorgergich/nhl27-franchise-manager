-- runs the changed panel code with a stand-in for the game
local f=assert(io.open(arg[1],"rb")); local src=f:read("*a"); f:close(); assert(loadstring(src))
local keep,reply,asked={},nil,nil
local function cut(name) local a=src:find("function HubMenuService:"..name.."(",1,true); local b=src:find("\r\nend",a,true); return src:sub(a,b+4) end
HubMenuService={}; for _,n in ipairs{"_AskWornLogos","_KeepWornLogos","_WornLogo"} do assert(loadstring(cut(n)))() end
local refreshed=0
local function new(online) local o=setmetatable({mIsOnlineMode=online},{__index=HubMenuService}); o.mHubMenuServiceAdapter={RequestService=function(_,q,cb) reply=cb; asked=q end,ClearDataSource=function() end,RefreshDataSource=function() refreshed=refreshed+1 end}; return o end
local function answer(logo) return {ResponseAsMapByUniqueId={worn_teams={Output={GameSetup={HomeTeamId=26,AwayTeamId=12,HomeJerseyId=7,AwayJerseyId=9},Teams={{TeamId=26,Jerseys={{JerseyId=6,JerseyIndex=0},{JerseyId=7,JerseyIndex=14}}},{TeamId=12,Jerseys={{JerseyId=9,JerseyIndex=3}}}}}},worn_logos={Output={LogoBackgroundByJerseyList={{TeamId=26,JerseyIndex=14,LogoAssetId=logo},{TeamId=12,JerseyIndex=3,LogoAssetId=-1}}}}}} end
local T,F={TeamId=26,TeamAssetId=26},{TeamId=12,TeamAssetId=12}
local o=new(false); o:_AskWornLogos(); assert(#asked.RequestList==2)
assert(o:_WornLogo("Home",T)==26); reply(true,answer(5012)); assert(refreshed==1); assert(o:_WornLogo("Home",T)==5012 and o:_WornLogo("Away",F)==12 and o.mWornStep==5)
assert(o:_WornLogo("Home",{TeamId=3,TeamAssetId=3})==3)
for _,bad in ipairs{false,{},{ResponseAsMapByUniqueId={}},{ResponseAsMapByUniqueId={worn_teams={}}}} do o=new(false); o:_AskWornLogos(); reply(false,bad or nil); assert(o:_WornLogo("Home",T)==26) end
asked=nil; o=new(true); o:_AskWornLogos(); assert(asked==nil and o:_WornLogo("Home",T)==26); assert(refreshed==1)
o=new(false); o:_AskWornLogos(); o:_WornLogo("Home",T); o.mHubMenuServiceAdapter=nil; reply(true,answer(5012)); print("script behaves")
