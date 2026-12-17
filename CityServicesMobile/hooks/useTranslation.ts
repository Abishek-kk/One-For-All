import { useCallback } from 'react';

import { departmentNames, translations, type TranslationKey } from '@/constants/translations';
import { useAppStore } from '@/store/appStore';
import type { Department } from '@/types/department';

/** Returns `t(key)` for the selected language, plus a department-name helper. */
export function useTranslation() {
  const language = useAppStore((state) => state.language);
  const t = useCallback((key: TranslationKey) => translations[language][key], [language]);
  const departmentName = useCallback(
    (department: Department) => departmentNames[language][department],
    [language],
  );
  return { t, departmentName, language };
}
