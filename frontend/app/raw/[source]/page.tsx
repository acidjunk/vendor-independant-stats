import { redirect } from "next/navigation";

export default async function Old({ params }: { params: Promise<{ source: string }> }) {
  redirect(`/vendor/${(await params).source}`);
}
