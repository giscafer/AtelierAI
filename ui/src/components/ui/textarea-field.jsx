import * as React from 'react';
import { Label } from '@/components/ui/label';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';

const TextareaField = React.forwardRef(({
  id,
  label,
  labelClassName,
  value = '',
  maxLength,
  showCount = false,
  hint,
  containerClassName,
  className,
  onChange,
  ...props
}, ref) => {
  const currentLength = String(value ?? '').length;
  const shouldShowCount = showCount || maxLength != null;

  const handleChange = (event) => {
    if (maxLength != null) {
      const nextValue = event.target.value.slice(0, maxLength);
      if (nextValue !== event.target.value) {
        event.target.value = nextValue;
      }
    }
    onChange?.(event);
  };

  return (
    <div className={cn('space-y-2', containerClassName)}>
      {(label || shouldShowCount) && (
        <div className="flex items-center justify-between gap-2">
          {label ? (
            <Label htmlFor={id} className={labelClassName}>
              {label}
            </Label>
          ) : (
            <span />
          )}
          {shouldShowCount && maxLength != null && (
            <span className="text-xs text-muted-foreground tabular-nums">
              {currentLength}/{maxLength}
            </span>
          )}
        </div>
      )}
      <Textarea
        ref={ref}
        id={id}
        value={value}
        maxLength={maxLength}
        onChange={handleChange}
        className={className}
        {...props}
      />
      {hint ? (
        <p className="text-xs text-muted-foreground">{hint}</p>
      ) : null}
    </div>
  );
});
TextareaField.displayName = 'TextareaField';

export { TextareaField };
