import type { Me } from '../../shared/api/generated/client/models'

export type TicketWorkspace = 'requester' | 'dispatcher' | 'assignee' | 'overview'

export function ticketWorkspace(user: Pick<Me, 'roles'>): TicketWorkspace {
  if (user.roles.includes('ADMIN')) return 'dispatcher'
  if (user.roles.includes('AHO_HEAD')) return 'overview'
  if (user.roles.includes('DISPATCHER')) return 'dispatcher'
  if (user.roles.includes('ASSIGNEE')) return 'assignee'
  return 'requester'
}
