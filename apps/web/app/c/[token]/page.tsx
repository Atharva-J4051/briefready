import ClientPage from "@/components/client/ClientPage";

// Public page for clients. No login. Next.js 14: params is a plain object.
export default function ClientTokenPage({ params }: { params: { token: string } }) {
  return <ClientPage token={params.token} />;
}
