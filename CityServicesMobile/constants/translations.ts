/**
 * UI strings for English and Tamil.
 * The Tamil strings are a first draft and must be reviewed by a native speaker
 * before release. Add keys to `en` first; TypeScript then requires them in `ta`.
 */
import type { Department } from '@/types/department';
import type { Language } from '@/types/settings';

const en = {
  'tab.home': 'Home',
  'tab.report': 'Report',
  'tab.tasks': 'My Tasks',
  'tab.notifications': 'Notifications',
  'tab.profile': 'Profile',

  'greeting.morning': 'Good Morning',
  'greeting.afternoon': 'Good Afternoon',
  'greeting.evening': 'Good Evening',

  'home.workSummary': 'Work Summary',
  'home.alerts': 'Urban ATC Alerts',
  'home.verifications': 'Pending Verifications',
  'home.recentActivity': 'Recent Activity',
  'home.quickAccess': 'Quick Access',

  'quick.reportIncident': 'Report Incident',
  'quick.plannedWork': 'Planned Work',
  'quick.verification': 'Verification',
  'quick.actionPlans': 'Action Plans',
  'quick.workHistory': 'Work History',

  'report.title': 'Report',
  'report.description': 'Submit planned work or report an unexpected issue.',
  'report.unexpectedIncident': 'Unexpected Incident',
  'report.plannedWork': 'Planned Work',
  'report.recentReports': 'My Recent Reports',
  'report.history': 'History',

  'status.all': 'All',
  'status.pending': 'Pending',
  'status.approved': 'Approved',
  'status.in_progress': 'In Progress',
  'status.completed': 'Completed',

  'action.viewAll': 'View All',
  'action.retry': 'Try Again',
  'action.cancel': 'Cancel',
  'action.submit': 'Submit',
  'action.logout': 'Log Out',

  'profile.employeeId': 'Employee ID',
  'profile.department': 'Department',
  'profile.contact': 'Contact',
  'profile.language': 'Language',
  'profile.notifications': 'Notification Preferences',
  'profile.appInfo': 'App Information',
  'profile.designation': 'Designation',
  'profile.zone': 'Zone',
  'profile.phone': 'Phone',
  'profile.email': 'Email',
  'profile.supervisor': 'Supervisor',
  'profile.changePhoto': 'Change Photo',

  'common.sampleData': 'Sample data',
} as const;

export type TranslationKey = keyof typeof en;

const ta: Record<TranslationKey, string> = {
  'tab.home': 'முகப்பு',
  'tab.report': 'அறிக்கை',
  'tab.tasks': 'என் பணிகள்',
  'tab.notifications': 'அறிவிப்புகள்',
  'tab.profile': 'சுயவிவரம்',

  'greeting.morning': 'காலை வணக்கம்',
  'greeting.afternoon': 'மதிய வணக்கம்',
  'greeting.evening': 'மாலை வணக்கம்',

  'home.workSummary': 'பணி சுருக்கம்',
  'home.alerts': 'Urban ATC எச்சரிக்கைகள்',
  'home.verifications': 'நிலுவையில் உள்ள சரிபார்ப்புகள்',
  'home.recentActivity': 'சமீபத்திய செயல்பாடுகள்',
  'home.quickAccess': 'விரைவு அணுகல்',

  'quick.reportIncident': 'சம்பவத்தைப் புகாரளி',
  'quick.plannedWork': 'திட்டமிட்ட பணி',
  'quick.verification': 'சரிபார்ப்பு',
  'quick.actionPlans': 'செயல் திட்டங்கள்',
  'quick.workHistory': 'பணி வரலாறு',

  'report.title': 'அறிக்கை',
  // Kept in English until a native speaker provides the translation.
  'report.description': 'Submit planned work or report an unexpected issue.',
  'report.unexpectedIncident': 'எதிர்பாராத சம்பவம்',
  'report.plannedWork': 'திட்டமிட்ட பணி',
  'report.recentReports': 'என் சமீபத்திய அறிக்கைகள்',
  'report.history': 'வரலாறு',

  'status.all': 'அனைத்தும்',
  'status.pending': 'நிலுவையில்',
  'status.approved': 'அங்கீகரிக்கப்பட்டது',
  'status.in_progress': 'நடைபெறுகிறது',
  'status.completed': 'முடிந்தது',

  'action.viewAll': 'அனைத்தையும் காண்க',
  'action.retry': 'மீண்டும் முயற்சிக்கவும்',
  'action.cancel': 'ரத்து செய்',
  'action.submit': 'சமர்ப்பிக்கவும்',
  'action.logout': 'வெளியேறு',

  'profile.employeeId': 'பணியாளர் எண்',
  'profile.department': 'துறை',
  'profile.contact': 'தொடர்பு',
  'profile.language': 'மொழி',
  'profile.notifications': 'அறிவிப்பு விருப்பங்கள்',
  'profile.appInfo': 'செயலி தகவல்',
  'profile.designation': 'பதவி',
  'profile.zone': 'மண்டலம்',
  'profile.phone': 'தொலைபேசி',
  'profile.email': 'மின்னஞ்சல்',
  'profile.supervisor': 'மேற்பார்வையாளர்',
  'profile.changePhoto': 'புகைப்படத்தை மாற்று',

  'common.sampleData': 'மாதிரித் தரவு',
};

export const translations: Record<Language, Record<TranslationKey, string>> = { en, ta };

export const departmentNames: Record<Language, Record<Department, string>> = {
  en: {
    'Water Management': 'Water Management',
    'Roads & Traffic': 'Roads & Traffic',
    Electricity: 'Electricity',
    'Waste Management': 'Waste Management',
  },
  ta: {
    'Water Management': 'நீர் மேலாண்மை',
    'Roads & Traffic': 'சாலைகள் & போக்குவரத்து',
    Electricity: 'மின்சாரம்',
    'Waste Management': 'கழிவு மேலாண்மை',
  },
};

export const languageOptions: { value: Language; label: string; nativeLabel: string }[] = [
  { value: 'en', label: 'English', nativeLabel: 'English' },
  { value: 'ta', label: 'Tamil', nativeLabel: 'தமிழ்' },
];
