import { useParams } from 'react-router';
import { PagePlaceholder } from '../../components/PagePlaceholder';

export function TicketPage() {
  const { ticketId } = useParams();
  return (
    <PagePlaceholder
      title="Your ticket"
      description={`Live position and estimated wait for ticket ${ticketId ?? ''}.`}
    />
  );
}
