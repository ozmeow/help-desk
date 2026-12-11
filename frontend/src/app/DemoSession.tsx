import { useQuery } from '@tanstack/react-query'

type DemoActor = { id: string; label: string }

export function DemoSession({ userId }: { userId: string }) {
  const actors = useQuery({
    queryKey: ['demo-actors'],
    queryFn: async ({ signal }): Promise<DemoActor[]> => {
      const response = await fetch('/__demo/session', { signal })
      if (!response.ok) throw new Error('Список демопрофилей недоступен')
      return response.json()
    },
    staleTime: Infinity,
  })
  return <form className="demo-marker" method="post" action="/__demo/session">
    <span>Демоверсия</span>
    {actors.data && <select name="actor" aria-label="Роль в демоверсии" defaultValue={userId} onChange={event => event.currentTarget.form?.requestSubmit()}>
      {actors.data.map(actor => <option key={actor.id} value={actor.id}>{actor.label}</option>)}
    </select>}
  </form>
}
