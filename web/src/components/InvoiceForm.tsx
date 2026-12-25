import { CircleAlert, Plus, Trash2, TriangleAlert } from "lucide-react";
import { createContext, use, useState, type ReactNode } from "react";
import { Link } from "react-router";
import type { Problem } from "../api/types";
import {
  EMPTY_ITEM,
  ITEM_FIELDS,
  parse,
  SECTIONS,
  toText,
  TOTAL_FIELDS,
  type FieldSpec,
  type FormValues,
} from "../lib/invoiceForm";
import { STATES } from "../lib/states";
import { Button, Card } from "./ui";

interface FormProps {
  values: FormValues;
  onChange: (values: FormValues) => void;
  problems: Problem[];
  errors: Record<string, string>; // typed text that cannot be understood
  readOnly: boolean;
}

const FormContext = createContext<Pick<FormProps, "problems" | "errors" | "readOnly">>({
  problems: [],
  errors: {},
  readOnly: true,
});

export const fieldId = (path: string) => `field-${path}`;

export function InvoiceForm({ values, onChange, problems, errors, readOnly }: FormProps) {
  const setMain = (name: string, text: string) =>
    onChange({ ...values, main: { ...values.main, [name]: text } });
  const setItem = (index: number, name: string, text: string) =>
    onChange({
      ...values,
      items: values.items.map((item, at) => (at === index ? { ...item, [name]: text } : item)),
    });

  const mainField = (spec: FieldSpec) => (
    <Field
      key={spec.name}
      spec={spec}
      path={spec.name}
      value={values.main[spec.name] ?? ""}
      onChange={(text) => setMain(spec.name, text)}
    />
  );

  return (
    <FormContext value={{ problems, errors, readOnly }}>
      <div className="grid gap-4">
        {SECTIONS.map((section) => (
          <FormCard key={section.title} title={section.title}>
            <div className="grid gap-x-4 gap-y-4 sm:grid-cols-2">{section.fields.map(mainField)}</div>
          </FormCard>
        ))}

        <FormCard title="Items">
          <div className="grid gap-6">
            {values.items.length === 0 && <p className="text-muted">No items were read.</p>}
            {values.items.map((item, index) => (
              <fieldset
                key={index}
                className="border-t border-line pt-5 first:border-t-0 first:pt-0"
              >
                <legend className="sr-only">Item {index + 1}</legend>
                <div className="mb-3 flex h-8 items-center justify-between">
                  <span className="font-medium" aria-hidden>
                    Item {index + 1}
                  </span>
                  {!readOnly && (
                    <button
                      type="button"
                      aria-label={`Remove item ${index + 1}`}
                      title="Remove item"
                      onClick={() =>
                        onChange({ ...values, items: values.items.filter((_, at) => at !== index) })
                      }
                      className="grid size-8 place-items-center rounded-lg text-muted hover:bg-canvas"
                    >
                      <Trash2 className="size-4" aria-hidden />
                    </button>
                  )}
                </div>
                <div className="grid grid-cols-2 gap-x-4 gap-y-4 sm:grid-cols-3">
                  {ITEM_FIELDS.map((spec) => (
                    <Field
                      key={spec.name}
                      spec={spec}
                      path={`items.${index}.${spec.name}`}
                      value={item[spec.name] ?? ""}
                      onChange={(text) => setItem(index, spec.name, text)}
                      wide={spec.name === "description"}
                    />
                  ))}
                </div>
              </fieldset>
            ))}
            {!readOnly && (
              <div>
                <Button
                  look="secondary"
                  onClick={() => onChange({ ...values, items: [...values.items, EMPTY_ITEM] })}
                >
                  <Plus className="size-4" aria-hidden />
                  Add item
                </Button>
              </div>
            )}
          </div>
        </FormCard>

        <FormCard title="Totals">
          <div className="grid grid-cols-2 gap-x-4 gap-y-4 sm:grid-cols-3">
            {TOTAL_FIELDS.map(mainField)}
          </div>
        </FormCard>
      </div>
    </FormContext>
  );
}

function FormCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="p-5">
      <h2 className="mb-4 text-base font-semibold">{title}</h2>
      {children}
    </Card>
  );
}

const CHOICES: Partial<Record<FieldSpec["kind"], [value: string, label: string][]>> = {
  state: STATES.map(([code, name]) => [code, `${name} (${code})`]),
  document: [
    ["tax_invoice", "Tax invoice"],
    ["bill_of_supply", "Bill of supply"],
    ["other", "Other"],
  ],
  yesno: [
    ["yes", "Yes"],
    ["no", "No"],
  ],
};

function Field({
  spec,
  path,
  value,
  onChange,
  wide = false,
}: {
  spec: FieldSpec;
  path: string;
  value: string;
  onChange: (text: string) => void;
  wide?: boolean;
}) {
  const form = use(FormContext);
  const [left, setLeft] = useState(false); // only complain after the person has left the field
  const mine = form.problems.filter((problem) => problem.field === path);
  const typing = left ? form.errors[path] : undefined;
  const isError = typing !== undefined || mine.some((problem) => problem.severity === "error");
  const id = fieldId(path);
  const choices = CHOICES[spec.kind];
  const number = ["money", "rate", "quantity"].includes(spec.kind);

  const border = isError
    ? "border-error bg-error-soft"
    : mine.length
      ? "border-warning bg-warning-soft"
      : form.readOnly
        ? "border-line bg-canvas"
        : "border-line-strong bg-surface";
  const shared = {
    id,
    value,
    "aria-invalid": isError || undefined,
    "aria-describedby": typing || mine.length ? `${id}-help` : undefined,
    className:
      `h-10 w-full min-w-0 rounded-lg border px-3 focus:border-accent disabled:text-ink ` +
      `disabled:opacity-100 ${border} ${number ? "amount text-right" : ""}`,
  };

  return (
    // A long explanation needs the whole row, so it never gets squeezed into a narrow column.
    <div className={wide || typing || mine.length ? "col-span-full" : "min-w-0"}>
      <label htmlFor={id} className="mb-1.5 block text-muted">
        {spec.label}
      </label>
      {choices ? (
        <select {...shared} disabled={form.readOnly} onChange={(e) => onChange(e.target.value)}>
          <option value="">Not stated</option>
          {choices.map(([code, label]) => (
            <option key={code} value={code}>
              {label}
            </option>
          ))}
        </select>
      ) : (
        <input
          {...shared}
          readOnly={form.readOnly}
          inputMode={number ? "decimal" : undefined}
          placeholder={spec.kind === "date" && !form.readOnly ? "DD/MM/YYYY" : undefined}
          autoComplete="off"
          onChange={(event) => onChange(event.target.value)}
          onBlur={() => {
            setLeft(true);
            // Tidy what was typed: "1800" becomes "1,800.00".
            const result = parse(spec.kind, value);
            if (!form.readOnly && "value" in result) onChange(toText(spec.kind, result.value));
          }}
        />
      )}
      {(typing || mine.length > 0) && (
        <div id={`${id}-help`} className="mt-1.5 grid gap-1">
          {typing && <p className="text-error">{typing}</p>}
          {mine.map((problem) => (
            <ProblemReason key={problem.code + problem.related_invoice_id} problem={problem} />
          ))}
        </div>
      )}
    </div>
  );
}

export function ProblemReason({ problem }: { problem: Problem }) {
  const error = problem.severity === "error";
  const Icon = error ? CircleAlert : TriangleAlert;
  return (
    <p className={`flex items-start gap-1.5 ${error ? "text-error" : "text-warning"}`}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-label={error ? "Error" : "Warning"} />
      <span>
        {problem.reason}
        {problem.related_invoice_id && (
          <>
            {" "}
            <Link to={`/invoices/${problem.related_invoice_id}`} className="font-medium underline">
              Open the earlier invoice
            </Link>
          </>
        )}
      </span>
    </p>
  );
}
