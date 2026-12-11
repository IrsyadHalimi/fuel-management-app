import { Layers } from 'lucide-react';
import { cn } from '../../utils/cn';
import { Heading, Icon } from '../atoms';

export function BrandLogo({
  name = 'ClarityBase',
  icon = Layers,
  onClick,
  className,
}) {
  return (
    <div
      onClick={onClick}
      className={cn(
        'inline-flex items-center gap-2.5 select-none',
        onClick && 'cursor-pointer',
        className
      )}
    >
      <div className="w-8 h-8 bg-sky text-surface shadow-xs flex items-center justify-center shrink-0">
        <Icon as={icon} size="md" />
      </div>
      <Heading as="span" size="lg" tone="primary">
        {name}
      </Heading>
    </div>
  );
}
