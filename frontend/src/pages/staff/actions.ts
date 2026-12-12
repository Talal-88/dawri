import type { StaffTicket, TicketAction } from '../../api/staff';

/** Which actions fit the current ticket's status. */
export function allowedActions(ticket: StaffTicket | null): TicketAction[] {
  if (ticket === null) return [];
  if (ticket.status === 'called') return ['serve', 'recall', 'no-show'];
  if (ticket.status === 'serving') return ['complete'];
  return [];
}
