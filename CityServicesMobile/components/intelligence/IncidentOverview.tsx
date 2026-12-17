import { View } from 'react-native';

import { DepartmentTag } from '@/components/common';
import { Badge, Divider, InfoRow } from '@/components/ui';
import { departmentForCode, humanize, isServerDepartment } from '@/constants/intelligence';
import type { ServerIncident } from '@/types/intelligence';
import { formatDateTime } from '@/utils/date';

/** The incident as stored on the Urban ATC server. */
export function IncidentOverview({ incident }: { incident: ServerIncident }) {
  const department = incident.department.code;
  return (
    <View>
      <InfoRow label="Incident number" value={incident.incident_number} />
      <InfoRow label="Title" value={incident.title} stacked />
      <InfoRow label="Department">
        {isServerDepartment(department) ? (
          <DepartmentTag department={departmentForCode[department]} />
        ) : (
          <Badge label={incident.department.name} color="textSecondary" background="surfaceMuted" />
        )}
      </InfoRow>
      <InfoRow label="Status">
        <Badge label={humanize(incident.status)} color="primary" background="primarySubtle" />
      </InfoRow>
      <InfoRow
        label="Severity"
        value={`${humanize(incident.severity)}${incident.situation ? ` · ${humanize(incident.situation)}` : ''}`}
      />
      <InfoRow label="Reported" value={formatDateTime(incident.reported_at)} />
      <InfoRow
        label="Location"
        value={`${incident.location_description ?? 'No address recorded'}\n${incident.latitude === 0 && incident.longitude === 0 ? 'No GPS location' : `GPS ${incident.latitude.toFixed(5)}, ${incident.longitude.toFixed(5)}`}`}
        stacked
      />
      <Divider />
      <InfoRow label="Description" value={incident.description} stacked />
    </View>
  );
}
