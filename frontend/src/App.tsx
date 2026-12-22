import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ClaimsDashboard } from './components/ClaimsDashboard';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ClaimsDashboard />
    </QueryClientProvider>
  );
}

export default App;