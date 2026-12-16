-- Read-only export of the Live Editor players table for scouting reconciliation.
-- It reads records only; it does not call setters or modify the save/database.

local output_path = "C:\\Users\\alang\\Documents\\FC26-Preparacao\\Project_Atlas_Tracker_v1.2.7\\scouting-2026-27\\liveeditor_players.csv"

local function csv(value)
    if value == nil then return "" end
    local s = tostring(value)
    s = string.gsub(s, '"', '""')
    if string.find(s, '[,\r\n"]') then s = '"' .. s .. '"' end
    return s
end

local file, err = io.open(output_path, "w+")
if file == nil then
    MessageBox("Live Editor export failed", tostring(err))
    return
end

file:write("playerid,overallrating,preferredfoot,value,wage,teamid,contract_status,preferredposition1,preferredposition2,preferredposition3,preferredposition4,trait1,trait2,icontrait1,icontrait2\n")

-- Career Mode contracts hold the registered weekly wage. The players table
-- contains attributes and positions, so join the records by player ID.
local contracts = {}
local contract_table = LE.db:GetTable("career_playercontract")
local contract_record = contract_table:GetFirstRecord()
local contract_count = 0
while contract_record > 0 do
    local contract_playerid = contract_table:GetRecordFieldValue(contract_record, "playerid")
    if contract_playerid ~= nil then
        contracts[tostring(contract_playerid)] = {
            wage = contract_table:GetRecordFieldValue(contract_record, "wage"),
            teamid = contract_table:GetRecordFieldValue(contract_record, "teamid"),
            contract_status = contract_table:GetRecordFieldValue(contract_record, "contract_status")
        }
        contract_count = contract_count + 1
    end
    contract_record = contract_table:GetNextValidRecord()
end

local players = LE.db:GetTable("players")
local record = players:GetFirstRecord()
local count = 0

while record > 0 do
    local playerid = players:GetRecordFieldValue(record, "playerid")
    local overall = players:GetRecordFieldValue(record, "overallrating")
    local preferredfoot = players:GetRecordFieldValue(record, "preferredfoot")
    local value = players:GetRecordFieldValue(record, "value")
    local contract = contracts[tostring(playerid)] or {}
    local pos1 = players:GetRecordFieldValue(record, "preferredposition1")
    local pos2 = players:GetRecordFieldValue(record, "preferredposition2")
    local pos3 = players:GetRecordFieldValue(record, "preferredposition3")
    local pos4 = players:GetRecordFieldValue(record, "preferredposition4")
    local trait1 = players:GetRecordFieldValue(record, "trait1")
    local trait2 = players:GetRecordFieldValue(record, "trait2")
    local icontrait1 = players:GetRecordFieldValue(record, "icontrait1")
    local icontrait2 = players:GetRecordFieldValue(record, "icontrait2")

    file:write(table.concat({
        csv(playerid), csv(overall), csv(preferredfoot), csv(value), csv(contract.wage), csv(contract.teamid),
        csv(contract.contract_status), csv(pos1), csv(pos2), csv(pos3), csv(pos4),
        csv(trait1), csv(trait2), csv(icontrait1), csv(icontrait2)
    }, ","), "\n")
    count = count + 1
    record = players:GetNextValidRecord()
end

file:close()
MessageBox("Live Editor export complete", string.format("Wrote %d player rows and %d contract rows to:\n%s", count, contract_count, output_path))
