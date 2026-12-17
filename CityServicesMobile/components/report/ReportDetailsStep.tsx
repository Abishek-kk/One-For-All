import { View } from 'react-native';

import { Divider } from '@/components/ui';
import type { useIncidentReportForm } from '@/hooks/useIncidentReportForm';
import type { IncidentField } from '@/types/incident';

import { CategorySelector } from './CategorySelector';
import { DepartmentSelector } from './DepartmentSelector';
import { DurationSelector } from './DurationSelector';
import { IncidentDetailsForm } from './IncidentDetailsForm';
import { ReportTypeSelector } from './ReportTypeSelector';
import { SeveritySelector } from './SeveritySelector';

export interface ReportDetailsStepProps {
  form: ReturnType<typeof useIncidentReportForm>;
  /** Reports each section's y offset so the screen can scroll to the first error. */
  onFieldLayout: (fields: IncidentField[], y: number) => void;
}

/**
 * Step 1: the report details from Feature 03. Rendered as a fragment so each
 * section is a direct child of the scroll content and its layout y is absolute.
 */
export function ReportDetailsStep({ form, onFieldLayout }: ReportDetailsStepProps) {
  const { draft, errors, submitting } = form;

  return (
    <>
      <View onLayout={(event) => onFieldLayout(['reportType'], event.nativeEvent.layout.y)}>
        <ReportTypeSelector
          value={draft.reportType}
          onChange={form.setReportType}
          error={errors.reportType}
          disabled={submitting}
        />
      </View>

      <View onLayout={(event) => onFieldLayout(['department'], event.nativeEvent.layout.y)}>
        <DepartmentSelector
          value={draft.department}
          onChange={form.setDepartment}
          error={errors.department}
          disabled={submitting}
        />
      </View>

      <View onLayout={(event) => onFieldLayout(['category'], event.nativeEvent.layout.y)}>
        <CategorySelector
          department={draft.department}
          value={draft.categoryId}
          onChange={form.setCategory}
          error={errors.category}
          disabled={submitting}
        />
      </View>

      <Divider />

      <View
        onLayout={(event) => onFieldLayout(['title', 'description'], event.nativeEvent.layout.y)}
      >
        <IncidentDetailsForm
          reportType={draft.reportType}
          title={draft.title}
          description={draft.description}
          onTitleChange={form.setTitle}
          onDescriptionChange={form.setDescription}
          errors={errors}
          disabled={submitting}
        />
      </View>

      <View onLayout={(event) => onFieldLayout(['severity'], event.nativeEvent.layout.y)}>
        <SeveritySelector
          reportType={draft.reportType}
          value={draft.severity}
          onChange={form.setSeverity}
          error={errors.severity}
          disabled={submitting}
        />
      </View>

      <DurationSelector
        value={draft.expectedDuration}
        onToggle={form.toggleExpectedDuration}
        disabled={submitting}
      />
    </>
  );
}
