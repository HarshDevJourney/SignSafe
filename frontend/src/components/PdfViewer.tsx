type Props = { src: string; title: string };

/** The browser's built-in PDF viewer: no worker setup, works on desktop and most phones. */
export default function PdfViewer({ src, title }: Props) {
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-surface shadow-sm">
      <iframe src={src} title={title} className="h-[440px] w-full lg:h-[700px]" />
    </div>
  );
}
