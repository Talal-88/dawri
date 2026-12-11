import { useParams } from 'react-router';
import { PagePlaceholder } from '../../components/PagePlaceholder';

export function DisplayPage() {
  const { slug } = useParams();
  return (
    <PagePlaceholder
      title="Display board"
      description={`Tickets being called at branch "${slug ?? ''}".`}
    />
  );
}
