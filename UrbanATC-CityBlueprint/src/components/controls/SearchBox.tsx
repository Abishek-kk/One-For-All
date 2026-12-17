/** Search by name or ID, filtered by category. */
import { useMemo, useState } from 'react';
import { SEARCH_CATEGORIES, type SearchIndex, type SearchResult } from '../../services/searchIndex';

export function SearchBox({ index, onPick }: { index: SearchIndex | null; onPick: (r: SearchResult) => void }) {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('all');
  const [open, setOpen] = useState(false);
  const results = useMemo(() => (index && open ? index.search(query, category) : []), [index, query, category, open]);
  return (
    <div className="relative flex flex-1 items-center gap-1" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}>
      <select
        value={category}
        onChange={(e) => { setCategory(e.target.value); setOpen(true); }}
        className="rounded-l border border-slate-300 bg-slate-50 px-2 py-1.5 text-sm"
        aria-label="Search category"
        data-testid="search-category"
      >
        {SEARCH_CATEGORIES.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
      </select>
      <input
        value={query}
        onChange={(e) => { setQuery(e.target.value); setOpen(true); }}
        onFocus={() => setOpen(true)}
        placeholder="Search roads, schools, hospitals, pipelines, substations… or an ID"
        className="min-w-0 flex-1 rounded-r border border-slate-300 px-3 py-1.5 text-sm outline-none focus:border-cyan-500"
        aria-label="Search features"
        data-testid="search-input"
      />
      {open && (query || category !== 'all') && (
        <ul className="absolute left-0 right-0 top-full z-[1500] mt-1 max-h-96 overflow-y-auto rounded border border-slate-200 bg-white shadow-lg" data-testid="search-results">
          {results.length === 0 && <li className="px-3 py-2 text-sm text-slate-500">No matching features.</li>}
          {results.map((r) => (
            <li key={`${r.id}-${r.title}`}>
              <button
                className="block w-full px-3 py-1.5 text-left hover:bg-cyan-50"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => { onPick(r); setOpen(false); }}
              >
                <div className="text-sm font-medium">{r.title}</div>
                <div className="text-[11px] text-slate-500">{r.subtitle}</div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
