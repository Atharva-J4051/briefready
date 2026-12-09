import Workspace from "@/components/workspace/Workspace";

// Next.js 14: route params are a plain object.
export default function ProjectPage({ params }: { params: { id: string } }) {
  const projectId = Number(params.id);
  return <Workspace projectId={projectId} />;
}
