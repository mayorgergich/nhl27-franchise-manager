-- runs the changed panel code with a stand-in for the game
local f=assert(io.open(arg[1],"rb")); local src=f:read("*a"); f:close(); assert(loadstring(src))
HubMenuService={}
for _,n in ipairs{"_AskWornLogos","_AskWorn","_KeepWornJerseys","_KeepWornLogo","_KeepWornLogos","_KeepWornList","_WornLogo"} do
  local a=assert(src:find("function HubMenuService:"..n.."(",1,true)); local b=src:find("\r\nend\r\n",a,true); assert(loadstring(src:sub(a,b+4)))()
end
local T,F={TeamAssetId=27},{TeamAssetId=12}
local refreshed,asked,pages=0,0,0
-- answers[urn part][context] = output; anything else is refused as the game's VMAdapter and ErrorHandler do it
local function new(online,answers,late)
  local o=setmetatable({mIsOnlineMode=online},{__index=HubMenuService}); local queue={}
  o.mHubMenuServiceAdapter={ClearDataSource=function() end,RefreshDataSource=function(_,id) assert(id=="GameStatsDataSource"); refreshed=refreshed+1 end,
    RequestService=function(_,q,good,bad) asked=asked+1; local r=q.RequestList[1]; local context=r.Input.Context
      queue[#queue+1]=function()
        local part=r.URN:find("identifiers",1,true) and "ids" or r.URN:find("logo-background",1,true) and "list" or "bio"; context=context or "all"
        if part=="bio" then assert(#r.Input.JerseyIdList==2) end
        local out=answers[part] and answers[part][context]
        if out then good(true,{ResponseAsMapByUniqueId={worn={Output=out}}}) elseif not bad or bad(3065,"x")~=true then pages=pages+1 end end end}
  o.run=function() while #queue>0 do table.remove(queue,1)() end end
  return o
end
local ids={HomeJerseyId=700,AwayJerseyId=900}
local function bios(h,a) return {JerseyBioList={{JerseyId=900,JerseyTeamId=12,JerseyIndex=3,Bio={ScoreClockLogo=a}},{JerseyId=700,JerseyTeamId=27,JerseyIndex=20,Bio={ScoreClockLogo=h}}}} end
local o=new(false,{ids={Gameplay=ids},bio={Gameplay=bios(5012,5020)}}); o:_AskWornLogos(); assert(o:_WornLogo("Home",T)==27); o.run()
assert(o:_WornLogo("Home",T)==5012 and o:_WornLogo("Away",F)==5020 and refreshed==1 and #o.mWornRows==7)
o=new(false,{ids={Gameplay=ids},bio={Gameplay=bios(-1,0)}}); o:_AskWornLogos(); o.run(); assert(o:_WornLogo("Home",T)==27 and o:_WornLogo("Away",F)==12 and refreshed==1)
local list={all={LogoBackgroundByJerseyList={{TeamId=27,JerseyIndex=19,LogoAssetId=1},{TeamId=27,JerseyIndex=20,LogoAssetId=5012},{TeamId=12,JerseyIndex=3,LogoAssetId=-1}}}}
o=new(false,{ids={Gameplay=ids},bio={Gameplay=bios(-1,-1)},list=list}); o:_AskWornLogos(); o.run(); assert(o:_WornLogo("Home",T)==5012 and o:_WornLogo("Away",F)==12 and #o.mWornRows==7)
o=new(false,{ids={League=ids},bio={Exhibition=bios(-1,5020)}}); o:_AskWornLogos(); o.run(); assert(o:_WornLogo("Home",T)==27 and o:_WornLogo("Away",F)==5020)
for _,bad in ipairs{{},{ids={Gameplay={}}},{ids={Gameplay=ids}},{ids={Gameplay=ids},bio={Gameplay={}}},{ids={Gameplay=ids},bio={Gameplay={JerseyBioList={{JerseyId=700}}}}}} do
  asked=0; o=new(false,bad); o:_AskWornLogos(); o.run(); assert(asked<=7 and o:_WornLogo("Home",T)==27 and o:_WornLogo("Away",F)==12) end
asked=0; o=new(true,{}); o:_AskWornLogos(); assert(asked==0 and o:_WornLogo("Home",T)==27)
o=new(false,{}); o:_AskWornLogos(); o.mHubMenuServiceAdapter=nil; o.run()
assert(pages==0,"an error page"); print("script behaves")
