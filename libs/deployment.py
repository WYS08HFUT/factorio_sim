"""Shared entity placement and tick control."""

import json
import time

from libs.capture import lua

PLACE = """
local a=storage.agent_characters[1] local s=a.surface local inv=a.get_main_inventory()
local parts=helpers.json_to_table('PLAN')
local built={}
for i,p in ipairs(parts) do
  p.force=a.force
  if not s.can_place_entity(p) then error("blocked "..i.." "..p.name) end
  if inv.remove{name=p.name,count=1}~=1 then error("missing "..p.name) end
  local e=s.create_entity(p)
  if not e then error("failed "..i) end
  if p.coal>0 then
    if inv.remove{name="coal",count=p.coal}~=p.coal then error("fuel") end
    if e.get_fuel_inventory().insert{name="coal",count=p.coal}~=p.coal then error("fuel insert") end
  end
  if p.recipe then e.set_recipe(p.recipe) end
  built[i]=e
end
"""


def advance(c, ticks, read):
    start = json.loads(lua(c, read))["tick"]
    response = lua(c, f"game.ticks_to_run={ticks}")
    if response:
        raise RuntimeError(response)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        time.sleep(0.15)
        row = json.loads(lua(c, read))
        if row["tick"] == start + ticks:
            return row
    raise RuntimeError(row)
