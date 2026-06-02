import { Card, CardTitle } from "@/components/ui/card";

export default function ResumePage() {
  return <div className="space-y-6"><div><h1 className="text-3xl font-bold tracking-tight">Resume analysis</h1><p className="mt-2 text-muted-foreground">Upload a resume to extract skills and improve job recommendations.</p></div><Card><CardTitle>Upload resume</CardTitle><div className="mt-5 rounded-xl border border-dashed p-10 text-center"><p className="font-medium">Drag and drop PDF, DOCX, or text resume</p><p className="mt-2 text-sm text-muted-foreground">Placeholder UI only. Local MVP stores resume data for development workflows.</p><button className="mt-5 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground">Choose file</button></div></Card></div>;
}
