import PrintBrief from "@/components/PrintBrief";

// Print-friendly brief. Use the browser's Print, then "Save as PDF".
export default function BriefPage({ params }: { params: { id: string; number: string } }) {
  return <PrintBrief projectId={Number(params.id)} number={Number(params.number)} />;
}
