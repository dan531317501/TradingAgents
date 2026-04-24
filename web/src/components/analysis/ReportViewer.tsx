import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

interface ReportViewerProps {
  content: string;
  title?: string;
}

const MD_CLASSES = [
  "prose prose-invert prose-sm max-w-none",
  "[&_h1]:text-lg [&_h1]:font-bold [&_h1]:text-[var(--color-text-primary)] [&_h1]:border-b [&_h1]:border-[var(--color-border)] [&_h1]:pb-2 [&_h1]:mb-4",
  "[&_h2]:text-base [&_h2]:font-semibold [&_h2]:text-[var(--color-text-primary)] [&_h2]:mt-6 [&_h2]:mb-3",
  "[&_h3]:text-sm [&_h3]:font-semibold [&_h3]:text-[var(--color-text-primary)] [&_h3]:mt-4 [&_h3]:mb-2",
  "[&_p]:text-[var(--color-text-secondary)] [&_p]:leading-relaxed [&_p]:mb-3",
  "[&_li]:text-[var(--color-text-secondary)] [&_ul]:list-disc [&_ul]:pl-5 [&_ol]:list-decimal [&_ol]:pl-5",
  "[&_strong]:text-[var(--color-text-primary)] [&_strong]:font-semibold",
  "[&_em]:text-[var(--color-accent-yellow)]",
  "[&_a]:text-[var(--color-accent-blue)] [&_a]:underline",
  "[&_hr]:border-[var(--color-border)] [&_hr]:my-4",
  "[&_blockquote]:border-l-2 [&_blockquote]:border-[var(--color-accent-blue)] [&_blockquote]:pl-4 [&_blockquote]:italic [&_blockquote]:text-[var(--color-text-muted)]",
  "[&_code]:bg-[var(--color-bg-tertiary)] [&_code]:px-1.5 [&_code]:py-0.5 [&_code]:rounded [&_code]:text-[var(--color-accent-green)] [&_code]:text-xs",
  "[&_pre]:bg-[var(--color-bg-tertiary)] [&_pre]:p-3 [&_pre]:rounded-lg [&_pre]:overflow-x-auto",
  "[&_table]:w-full [&_table]:text-xs [&_table]:border-collapse",
  "[&_thead]:bg-[var(--color-bg-tertiary)]",
  "[&_th]:text-left [&_th]:p-2 [&_th]:font-semibold [&_th]:text-[var(--color-text-primary)] [&_th]:border-b [&_th]:border-[var(--color-border)]",
  "[&_td]:p-2 [&_td]:text-[var(--color-text-secondary)] [&_td]:border-b [&_td]:border-[var(--color-border)]",
  "[&_tr:hover]:bg-[var(--color-bg-tertiary)]/50",
].join(" ");

export function ReportViewer({ content, title }: ReportViewerProps) {
  return (
    <div className="bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded-lg overflow-hidden">
      {title && (
        <div className="px-4 py-2 border-b border-[var(--color-border)]">
          <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">
            {title}
          </h3>
        </div>
      )}
      <div className={`p-4 ${MD_CLASSES}`}>
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
      </div>
    </div>
  );
}
