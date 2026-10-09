import { Compass } from 'lucide-react';
import { Link } from 'react-router-dom';
import { PageState } from '../components/ui/PageState';

export function NotFoundPage() {
  return <PageState kind="empty" icon={Compass} title="Page not found" description="The page you requested is not part of this workspace." action={<Link className="button button--primary" to="/meetings">Return to meetings</Link>} />;
}
