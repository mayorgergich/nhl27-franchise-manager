-- runs the changed panel code with a stand-in for the game
local f=assert(io.open(arg[1],"rb")); local src=f:read("*a"); f:close(); assert(loadstring(src))
HubMenuService={}
for _,n in ipairs{"_AskWornLogos","_AskWorn","_AskWornJerseys","_AskWornOf","_HaveWornLogos","_Wear"} do
  local a=assert(src:find("function HubMenuService:"..n.."(",1,true)); local b=src:find("\r\nend\r\n",a,true); assert(loadstring(src:sub(a,b+4)))()
end
-- what the game tells the panels: both clubs and the three stars
local function drawn(o,home,away)
  local p={Teams={HomeTeam={TeamAssetId=home or 12},AwayTeam={TeamAssetId=away or 27}},Stars={{TeamAssetId=27},{TeamAssetId=12},{TeamAssetId=99}}}
  o:_Wear(p); o:_Wear(p); return p.Teams.HomeTeam.TeamAssetId,p.Teams.AwayTeam.TeamAssetId,p.Stars
end
local refreshed,asked,pages=0,0,0
-- worn[context], logo[context][full number]; anything else is refused as the game's VMAdapter and ErrorHandler do it
local function run(worn,logo,online,gone)
  asked,refreshed=0,0
  local o=setmetatable({mIsOnlineMode=online},{__index=HubMenuService}); local queue={}
  o.mHubMenuServiceAdapter={RefreshDataSourceByServiceId=function(_,l) assert(#l==1 and l[1].serviceID=="teamPerformance" and l[1].input); refreshed=refreshed+1 end,
    RequestService=function(_,q,good,bad) asked=asked+1; local r=q.RequestList[1]; local c=r.Input.Context
      queue[#queue+1]=function()
        local out
        if r.URN:find("identifiers",1,true) then out=worn[c] else
          assert(#r.Input.JerseyIdList==2)
          if logo[c]=="none" then out={} elseif logo[c] then out={JerseyBioList={}}
            for i,id in ipairs(r.Input.JerseyIdList) do out.JerseyBioList[3-i]={JerseyId=id,JerseyTeamId=math.floor(id/100),JerseyIndex=id%100,Bio={ScoreClockLogo=logo[c][id] or -1}} end end
        end
        if out then good(true,{ResponseAsMapByUniqueId={worn={Output=out}}}) elseif not bad or bad(3065,"x")~=true then pages=pages+1 end end end}
  o:_AskWornLogos(); local h,a=drawn(o); assert(h==12 and a==27)
  if gone then o.mHubMenuServiceAdapter=nil end
  while #queue>0 do table.remove(queue,1)() end
  h,a=drawn(o); return h,a,o
end
local function ids(ht,h,at,a) return {HomeTeamId=ht,HomeJerseyId=h,AwayTeamId=at,AwayJerseyId=a} end
local function is(home,away,...) local h,a,o=run(...); assert(h==home and a==away,tostring(h).." "..tostring(a)); return o end
local now,full,logos=ids(12,4,27,20),ids(12,1204,27,2720),{[1204]=5020,[2720]=5012}
-- as the game answered in the match of 2027-01-01: the short numbers, the full ones, no franchise
local o=is(5020,5012,{Gameplay=now,Exhibition=full},{Gameplay={},Exhibition=logos}); assert(asked==3 and refreshed==1 and #o.mWornRows==3)
is(12,5012,{Gameplay=now,Exhibition=full},{Exhibition={[2720]=5012}})
is(12,27,{Gameplay=now,Exhibition=full},{Exhibition={}})
-- a franchise match after a match in Play Now with other jerseys or other teams
is(5020,5012,{Gameplay=now,Exhibition=ids(12,1205,27,2720),League=full},{Exhibition={[1205]=1,[2720]=2},League=logos})
is(12,27,{Gameplay=now,Exhibition=ids(3,304,5,520)},{Exhibition={[304]=5001,[520]=5017}})
is(12,27,{Gameplay=now,Exhibition=full},{Exhibition="none"})
is(12,27,{Gameplay=now,Exhibition=full},{}); is(12,27,{Gameplay=now},{}); is(12,27,{},{}); is(12,27,{Gameplay={},Exhibition=full},{Exhibition=logos})
is(12,27,{Gameplay=now,Exhibition=full},{Exhibition=logos},true); assert(asked==0)
is(12,27,{Gameplay=now,Exhibition=full},{Exhibition=logos},false,true)
-- the three stars wear their team's logo; one club against itself keeps the stars' own
local _,_,st=drawn(o); assert(st[1].TeamAssetId==5012 and st[2].TeamAssetId==5020 and st[3].TeamAssetId==99)
local h,a,own=drawn(o,27,27); assert(h==5020 and a==5012 and own[1].TeamAssetId==27)
o:_Wear(nil); o:_Wear({}); o:_Wear({Teams={}})
assert(pages==0,"an error page"); print("script behaves")
