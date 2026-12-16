"use client";

import { FileText, UploadCloud } from "lucide-react";
import { useRef, useState } from "react";

type Props = { file: File | null; onFile: (file: File) => void; hint?: string; accept?: string };

export default function FileDropzone({
  file,
  onFile,
  hint = "PDF only, up to 10 MB",
  accept = "application/pdf,.pdf",
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  const open = () => inputRef.current?.click();

  return (
    <div
      role="button"
      tabIndex={0}
      aria-label="Choose a file"
      onClick={open}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          open();
        }
      }}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        const dropped = e.dataTransfer.files?.[0];
        if (dropped) onFile(dropped);
      }}
      className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors ${
        over ? "border-seal bg-seal-soft" : "border-line bg-surface hover:border-ink"
      }`}
    >
      {file ? (
        <>
          <FileText className="h-8 w-8 text-seal" aria-hidden />
          <p className="font-medium">{file.name}</p>
          <p className="text-sm text-muted">{(file.size / 1024).toFixed(0)} KB. Click to choose a different file.</p>
        </>
      ) : (
        <>
          <UploadCloud className="h-8 w-8 text-muted" aria-hidden />
          <p className="font-medium">Drop a file here, or click to browse</p>
          <p className="text-sm text-muted">{hint}</p>
        </>
      )}
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => {
          const picked = e.target.files?.[0];
          if (picked) onFile(picked);
          e.target.value = "";
        }}
      />
    </div>
  );
}
