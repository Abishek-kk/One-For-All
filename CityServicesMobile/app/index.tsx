import { Redirect } from 'expo-router';

import { useIsSignedIn } from '@/store/authStore';

/** Entry point: signed-in technicians go to the dashboard, everyone else to login. */
export default function Index() {
  const signedIn = useIsSignedIn();
  console.log('[diag] index', signedIn); // TEMP DIAG
  return <Redirect href={signedIn ? '/home' : '/login'} />;
}
