import { useParams } from 'react-router';
import { PagePlaceholder } from '../../components/PagePlaceholder';

export function JoinPage() {
  const { slug } = useParams();
  return (
    <PagePlaceholder
      title="Take a ticket"
      description={`Choose a service at branch "${slug ?? ''}" to join the queue.`}
    />
  );
}
