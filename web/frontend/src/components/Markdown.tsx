import { memo } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

/**
 * Renders CARL's answers.
 *
 * Safety: react-markdown does NOT render raw HTML (no rehype-raw here) and its
 * default urlTransform drops javascript: links, which matters because the text
 * comes from an LLM. Links open in a new tab with noopener.
 */
const components: Components = {
  h1: (p) => <h1 className="text-base font-semibold text-white mt-3 mb-1.5 first:mt-0" {...strip(p)} />,
  h2: (p) => <h2 className="text-[15px] font-semibold text-white mt-3 mb-1.5 first:mt-0" {...strip(p)} />,
  h3: (p) => <h3 className="text-sm font-semibold text-white mt-2.5 mb-1 first:mt-0" {...strip(p)} />,
  h4: (p) => <h4 className="text-sm font-medium text-gray-100 mt-2 mb-1 first:mt-0" {...strip(p)} />,
  p:  (p) => <p className="my-1.5 first:mt-0 last:mb-0" {...strip(p)} />,
  ul: (p) => <ul className="list-disc pl-5 my-1.5 space-y-0.5 marker:text-gray-500" {...strip(p)} />,
  ol: (p) => <ol className="list-decimal pl-5 my-1.5 space-y-0.5 marker:text-gray-500" {...strip(p)} />,
  li: (p) => <li className="pl-0.5" {...strip(p)} />,
  strong: (p) => <strong className="font-semibold text-white" {...strip(p)} />,
  em: (p) => <em className="italic" {...strip(p)} />,
  hr: () => <hr className="my-3 border-gray-700" />,
  blockquote: (p) => <blockquote className="my-2 border-l-2 border-indigo-500/60 pl-3 text-gray-400" {...strip(p)} />,
  a: ({ href, children }) => !href ? <span>{children}</span> : (
    <a href={href} target="_blank" rel="noopener noreferrer"
       className="text-indigo-400 underline underline-offset-2 hover:text-indigo-300 break-words">{children}</a>
  ),
  table: (p) => (
    <div className="my-2 overflow-x-auto rounded-lg border border-gray-700">
      <table className="min-w-full text-xs border-collapse" {...strip(p)} />
    </div>
  ),
  thead: (p) => <thead className="bg-gray-700/60 text-gray-100" {...strip(p)} />,
  th: (p) => <th className="px-2.5 py-1.5 text-left font-semibold border-b border-gray-600 whitespace-nowrap" {...strip(p)} />,
  td: (p) => <td className="px-2.5 py-1.5 border-t border-gray-700/70 align-top" {...strip(p)} />,
  // Fenced block => <pre><code class="language-x">; inline => bare <code>
  pre: (p) => <pre className="my-2 overflow-x-auto rounded-lg bg-gray-950 border border-gray-700 p-3 text-xs leading-relaxed" {...strip(p)} />,
  code: ({ className, children }) =>
    className
      ? <code className={`${className} font-mono text-gray-200`}>{children}</code>
      : <code className="font-mono text-[0.85em] px-1 py-0.5 rounded bg-gray-950/80 border border-gray-700 text-indigo-200">{children}</code>,
}

// react-markdown passes `node` (and others) through; keep it off DOM elements.
function strip<T extends object>(props: T): Omit<T, 'node' | 'ref'> {
  const { node: _n, ref: _r, ...rest } = props as T & { node?: unknown; ref?: unknown }
  return rest as Omit<T, 'node' | 'ref'>
}

function Markdown({ children }: { children: string }) {
  return <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{children}</ReactMarkdown>
}

// Streaming re-renders every token; memo keeps finished messages from re-parsing.
export default memo(Markdown)
