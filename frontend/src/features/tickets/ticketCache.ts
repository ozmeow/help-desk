import type { QueryClient } from '@tanstack/react-query'
import {
  getNotificationsListQueryKey, getTicketsListQueryKey, getTicketsRetrieveQueryKey,
} from '../../shared/api/generated/client'
import type { TicketDetail } from '../../shared/api/generated/client/models'

export async function publishTicket(client: QueryClient, ticket: TicketDetail) {
  const key = getTicketsRetrieveQueryKey(ticket.id)
  await client.cancelQueries({ queryKey: key, exact: true })
  client.setQueryData(key, ticket)
  void client.invalidateQueries({ queryKey: key, exact: true })
  void client.invalidateQueries({ queryKey: getTicketsListQueryKey() })
  void client.invalidateQueries({ queryKey: getNotificationsListQueryKey() })
}
