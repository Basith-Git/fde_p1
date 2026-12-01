import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ClaimsDashboard } from './components/ClaimsDashboard';

const queryClient = new QueryClient();

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ClaimsDashboard />
    </QueryClientProvider>
  );
}