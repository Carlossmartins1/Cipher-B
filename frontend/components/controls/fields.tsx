"use client";

import { useState, type ReactNode } from "react";

import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { parseNumberList } from "@/lib/format";
import { CircleHelp } from "lucide-react";

export function FieldLabel({ children, hint }: { children: ReactNode; hint?: string }) {
  return (
    <div className="flex items-center gap-1 text-xs font-medium text-muted-foreground">
      <span>{children}</span>
      {hint && (
        <Tooltip>
          <TooltipTrigger render={<CircleHelp className="size-3 cursor-help opacity-70" />} />
          <TooltipContent className="max-w-64 text-xs">{hint}</TooltipContent>
        </Tooltip>
      )}
    </div>
  );
}

/** Input numérico que permite escribir libremente y confirma en blur/Enter. */
export function NumberInput({
  value,
  onChange,
  step = 0.1,
  min,
  max,
  className,
  placeholder,
}: {
  value: number | null | undefined;
  onChange: (v: number | null) => void;
  step?: number;
  min?: number;
  max?: number;
  className?: string;
  placeholder?: string;
}) {
  const shown = value === null || value === undefined ? "" : String(value);
  const [text, setText] = useState(shown);
  const [synced, setSynced] = useState(shown);
  if (synced !== shown) {
    // El valor cambió desde fuera: sincroniza el texto (patrón de ajuste durante el render)
    setSynced(shown);
    setText(shown);
  }
  const commit = () => {
    const t = text.trim().replace(",", ".");
    if (t === "") return onChange(null);
    let n = Number(t);
    if (!Number.isFinite(n)) return setText(value == null ? "" : String(value));
    if (min !== undefined) n = Math.max(min, n);
    if (max !== undefined) n = Math.min(max, n);
    onChange(n);
  };
  return (
    <Input
      inputMode="decimal"
      className={className ?? "h-8 font-mono text-sm"}
      value={text}
      step={step}
      placeholder={placeholder}
      onChange={(e) => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && commit()}
    />
  );
}

export function NumberField({
  label,
  hint,
  value,
  onChange,
  min,
  max,
  step,
  suffix,
}: {
  label: string;
  hint?: string;
  value: number;
  onChange: (v: number) => void;
  min?: number;
  max?: number;
  step?: number;
  suffix?: string;
}) {
  return (
    <div className="space-y-1">
      <FieldLabel hint={hint}>{label}</FieldLabel>
      <div className="flex items-center gap-1.5">
        <NumberInput value={value} min={min} max={max} step={step} onChange={(v) => v !== null && onChange(v)} />
        {suffix && <span className="text-xs text-muted-foreground">{suffix}</span>}
      </div>
    </div>
  );
}

export function SliderField({
  label,
  hint,
  value,
  onChange,
  min,
  max,
  step = 0.1,
  suffix,
}: {
  label: string;
  hint?: string;
  value: number;
  onChange: (v: number) => void;
  min: number;
  max: number;
  step?: number;
  suffix?: string;
}) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <FieldLabel hint={hint}>{label}</FieldLabel>
        <div className="flex w-24 items-center gap-1">
          <NumberInput
            className="h-7 font-mono text-xs"
            value={value}
            min={min}
            max={max}
            step={step}
            onChange={(v) => v !== null && onChange(v)}
          />
          {suffix && <span className="text-xs text-muted-foreground">{suffix}</span>}
        </div>
      </div>
      <Slider
        value={[value]}
        min={min}
        max={max}
        step={step}
        onValueChange={(v) => onChange(Array.isArray(v) ? v[0] : (v as number))}
      />
    </div>
  );
}

/** Umbral opcional: checkbox para activarlo + valor. */
export function OptionalNumberField({
  label,
  hint,
  value,
  onChange,
  defaultValue,
  min,
  max,
}: {
  label: string;
  hint?: string;
  value: number | null | undefined;
  onChange: (v: number | null) => void;
  defaultValue: number;
  min?: number;
  max?: number;
}) {
  const enabled = value !== null && value !== undefined;
  return (
    <div className="flex items-center justify-between gap-2">
      <label className="flex items-center gap-2 text-xs">
        <Checkbox checked={enabled} onCheckedChange={(c) => onChange(c ? defaultValue : null)} />
        <FieldLabel hint={hint}>{label}</FieldLabel>
      </label>
      <div className="w-20">
        {enabled ? (
          <NumberInput className="h-7 font-mono text-xs" value={value} min={min} max={max} onChange={onChange} />
        ) : (
          <span className="block text-right text-xs text-muted-foreground">off</span>
        )}
      </div>
    </div>
  );
}

export function SwitchField({
  label,
  hint,
  checked,
  onChange,
}: {
  label: string;
  hint?: string;
  checked: boolean;
  onChange: (v: boolean) => void;
}) {
  return (
    <label className="flex items-center justify-between gap-2">
      <FieldLabel hint={hint}>{label}</FieldLabel>
      <Switch checked={checked} onCheckedChange={(c) => onChange(c)} />
    </label>
  );
}

export function SelectField<T extends string>({
  label,
  hint,
  value,
  options,
  onChange,
}: {
  label: string;
  hint?: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div className="space-y-1">
      <FieldLabel hint={hint}>{label}</FieldLabel>
      <Select
        items={options}
        value={value}
        onValueChange={(v) => v !== null && onChange(v as T)}
      >
        <SelectTrigger className="h-8 w-full text-sm">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

export function CheckList<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { value: T; label: string }[];
  value: T[];
  onChange: (v: T[]) => void;
}) {
  return (
    <div className="grid gap-1.5">
      {options.map((o) => (
        <label key={o.value} className="flex items-center gap-2 text-xs">
          <Checkbox
            checked={value.includes(o.value)}
            onCheckedChange={(c) => onChange(c ? [...value, o.value] : value.filter((x) => x !== o.value))}
          />
          {o.label}
        </label>
      ))}
    </div>
  );
}

/** Lista numérica editable como texto ("1, 1.5, 2"). */
export function NumberListField({
  label,
  hint,
  value,
  onChange,
}: {
  label: string;
  hint?: string;
  value: number[];
  onChange: (v: number[]) => void;
}) {
  const shown = value.join(", ");
  const [text, setText] = useState(shown);
  const [synced, setSynced] = useState(shown);
  if (synced !== shown) {
    setSynced(shown);
    setText(shown);
  }
  return (
    <div className="space-y-1">
      <FieldLabel hint={hint}>{label}</FieldLabel>
      <Input
        className="h-8 font-mono text-sm"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => {
          const parsed = parseNumberList(text);
          if (parsed.length) onChange(parsed);
          else setText(value.join(", "));
        }}
      />
    </div>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="space-y-1">
      <Label className="sr-only">{label}</Label>
      <FieldLabel hint={hint}>{label}</FieldLabel>
      {children}
    </div>
  );
}
