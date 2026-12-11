import { cn } from '../../utils/cn';
import { Badge, Heading, Icon, Surface, Text } from '../atoms';

/**
 * StatCard Molecule (Admin KPI Card from Template 1)
 */
export function StatCard({
  label,
  value,
  delta,
  deltaVariant = 'sky',
  icon,
  iconTone = 'text-sky',
  className,
}) {
  return (
    <Surface elevation="sm" className={cn('p-5 flex flex-col gap-2.5 min-w-0', className)}>
      <div className="flex items-center justify-between gap-2">
        <Text as="span" size="sm" weight="semibold" tone="secondary" className="uppercase tracking-[0.05em]">
          {label}
        </Text>
        {icon && <Icon as={icon} size="sm" className={iconTone} />}
      </div>
      <Heading as="div" size="xl" tone="primary" className="tabular-nums">
        {value}
      </Heading>
      {delta && (
        <div>
          <Badge variant={deltaVariant}>{delta}</Badge>
        </div>
      )}
    </Surface>
  );
}

/**
 * FeatureCard Molecule (Landing Page Pillar Card from Template 1)
 */
export function FeatureCard({
  title,
  description,
  icon,
  barTone = 'skyLight',
  className,
}) {
  const barColors = {
    skyLight: 'bg-sky-light',
    sky: 'bg-sky',
    brand: 'bg-brand',
  };

  return (
    <Surface elevation="sm" className={cn('p-6 flex flex-col', className)}>
      <div className={cn('w-full h-[3px] mb-4', barColors[barTone])} />
      {icon && (
        <div className="w-10 h-10 bg-sky-soft text-sky flex items-center justify-center mb-4">
          <Icon as={icon} size="md" />
        </div>
      )}
      <Heading as="h3" size="lg" tone="primary">
        {title}
      </Heading>
      <Text size="md" tone="secondary" className="mt-2">
        {description}
      </Text>
    </Surface>
  );
}
