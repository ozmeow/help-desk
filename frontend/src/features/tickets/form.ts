import { z } from 'zod'
import {
  TicketsCreateBody, ticketsCreateBodyDescriptionMax, ticketsCreateBodyTitleMax, ticketsCreateBodyTitleMin,
} from '../../shared/api/generated/schemas.ts'

export function ticketTitle(description: string) {
  return Array.from(description.trim().replace(/\r\n?|\n/g, ' ')).slice(0, ticketsCreateBodyTitleMax).join('')
}

// OpenAPI and Django count Unicode code points. Zod's string.max() counts UTF-16 code units.
export const requesterTicketBody = TicketsCreateBody.extend({
  title: z.string().min(ticketsCreateBodyTitleMin).refine(value => Array.from(value).length <= ticketsCreateBodyTitleMax),
  description: z.string().min(1, 'Опишите проблему.').refine(
    value => Array.from(value).length <= ticketsCreateBodyDescriptionMax,
    `Сократите описание до ${ticketsCreateBodyDescriptionMax} символов.`,
  ),
})
