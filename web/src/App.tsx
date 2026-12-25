import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { FileQuestion } from "lucide-react";
import { createBrowserRouter, Link, RouterProvider } from "react-router";
import { ApiError } from "./api/client";
import { Layout } from "./components/Layout";
import { buttonStyle, Card, EmptyState, ErrorState } from "./components/ui";
import { DashboardPage } from "./pages/DashboardPage";
import { HistoryPage } from "./pages/HistoryPage";
import { ReviewPage } from "./pages/ReviewPage";
import { UploadPage } from "./pages/UploadPage";

const client = new QueryClient({
  defaultOptions: {
    queries: {
      // Try once more if the server is away. "Not found" stays not found, so do not repeat that.
      retry: (count, error) => count < 1 && error instanceof ApiError && error.code === "OFFLINE",
      staleTime: 5_000,
    },
  },
});

const router = createBrowserRouter([
  {
    element: <Layout />,
    errorElement: <Crashed />,
    children: [
      { path: "/", element: <DashboardPage /> },
      { path: "/upload", element: <UploadPage /> },
      { path: "/invoices/:id", element: <ReviewPage /> },
      { path: "/history", element: <HistoryPage /> },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

export function App() {
  return (
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}

function NotFound() {
  return (
    <Card>
      <EmptyState
        icon={FileQuestion}
        title="This page does not exist"
        action={
          <Link to="/" className={buttonStyle()}>
            Go to the dashboard
          </Link>
        }
      >
        The link may be old or mistyped.
      </EmptyState>
    </Card>
  );
}

function Crashed() {
  return (
    <main className="mx-auto max-w-xl p-6">
      <Card>
        <ErrorState
          error={new Error("Something went wrong on this page. Your saved data is safe.")}
          onRetry={() => window.location.reload()}
        />
      </Card>
    </main>
  );
}
