import { Landmark } from 'lucide-react';

/** The Urban ATC mark, as in the mobile app: the landmark icon on a tinted tile. */
export function LogoMark({ size = 'md', inverse = false }: { size?: 'sm' | 'md' | 'lg'; inverse?: boolean }) {
  const tile = { sm: 'size-8 rounded-md', md: 'size-10 rounded-lg', lg: 'size-12 rounded-xl' }[size];
  const icon = { sm: 'size-4', md: 'size-5', lg: 'size-6' }[size];
  return (
    <span aria-hidden className={`flex shrink-0 items-center justify-center ${tile} ${inverse ? 'bg-white/10 text-white' : 'bg-brand-100 text-brand-700'}`}>
      <Landmark className={icon} strokeWidth={1.75} />
    </span>
  );
}

export function Logo({ inverse = false, subtitle = 'Administration Console' }: { inverse?: boolean; subtitle?: string }) {
  return (
    <span className="flex items-center gap-3">
      <LogoMark inverse={inverse} />
      <span className="flex flex-col leading-tight">
        <span className={`text-[15px] font-semibold tracking-tight ${inverse ? 'text-white' : 'text-slate-900'}`}>Urban ATC</span>
        <span className={`text-xs ${inverse ? 'text-brand-100/70' : 'text-slate-500'}`}>{subtitle}</span>
      </span>
    </span>
  );
}
