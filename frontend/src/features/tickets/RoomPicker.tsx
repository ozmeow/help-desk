import { useState } from 'react'
import { useReferenceBuildingsList, useReferenceBuildingsFloorsList, useReferenceFloorsRoomsList } from '../../shared/api/generated/client'
import { Dialog, Feedback, Icon } from '../../shared/ui'

export type SelectedRoom = { buildingId: string; floorId: string; roomId: string; label: string }

export function RoomPicker({ value, onSelect, onDismiss }: {
  value: SelectedRoom | null; onSelect: (room: SelectedRoom) => void; onDismiss: () => void
}) {
  const [buildingId, setBuilding] = useState(value?.buildingId ?? '')
  const [floorId, setFloor] = useState(value?.floorId ?? '')
  const [roomId, setRoom] = useState(value?.roomId ?? '')
  const buildings = useReferenceBuildingsList()
  const floors = useReferenceBuildingsFloorsList(buildingId, { query: { enabled: !!buildingId } })
  const rooms = useReferenceFloorsRoomsList(floorId, { query: { enabled: !!floorId } })
  const building = buildings.data?.find(b => b.id === buildingId)
  const floor = floors.data?.find(f => f.id === floorId)
  const room = rooms.data?.find(r => r.id === roomId)
  const failed = [buildings, floors, rooms].find(q => q.isError)
  return <Dialog label="Выбор помещения" className="room-dialog" onDismiss={onDismiss}>
    <h2>Локация</h2><button className="close-button" aria-label="Закрыть выбор помещения" onClick={onDismiss}><Icon name="close" /></button>
    <label><span id="building-label">Корпус</span><select aria-labelledby="building-label" value={buildingId} onChange={e => { setBuilding(e.target.value); setFloor(''); setRoom('') }}>
      <option value="">{buildings.isLoading ? 'Загрузка…' : 'Выберите корпус'}</option>
      {buildings.data?.map(b => <option value={b.id} key={b.id}>{b.name}</option>)}
    </select></label>
    <label><span id="floor-label">Этаж</span><select aria-labelledby="floor-label" value={floorId} disabled={!building} onChange={e => { setFloor(e.target.value); setRoom('') }}>
      <option value="">{floors.isLoading ? 'Загрузка…' : 'Выберите этаж'}</option>
      {floors.data?.map(f => <option value={f.id} key={f.id}>{f.name}</option>)}
    </select></label>
    <label><span id="room-label">Помещение</span><select aria-labelledby="room-label" value={roomId} disabled={!floor} onChange={e => setRoom(e.target.value)}>
      <option value="">{rooms.isLoading ? 'Загрузка…' : 'Выберите помещение'}</option>
      {rooms.data?.map(r => <option value={r.id} key={r.id}>{r.name}</option>)}
    </select></label>
    {failed && <Feedback text="Не удалось загрузить локации." retry={() => void failed.refetch()} />}
    <button className="action" disabled={!building || !floor || !room} onClick={() => {
      if (building && floor && room) onSelect({ buildingId, floorId, roomId, label: `${building.name}, этаж ${floor.name}, пом. ${room.name}` })
    }}>Выбрать помещение</button>
  </Dialog>
}
