import { QueryClientProvider } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';

import { useStoresHydrated } from '@/hooks/useStoresHydrated';
import { queryClient } from '@/services/queryClient';
import { useMockDatabase } from '@/services/mock/mockDatabase'; // TEMP DIAG
import { useAppStore } from '@/store/appStore'; // TEMP DIAG
import { useAuthStore, useIsSignedIn } from '@/store/authStore';
import { theme } from '@/theme';

// Keep the splash screen up until the saved session and demo data are loaded.
void SplashScreen.preventAutoHideAsync();

console.log('[diag] root layout module loaded'); // TEMP DIAG

const detailHeader = { headerShown: true } as const;

// Expo Router already mounts a SafeAreaProvider at the root, so screens can
// use react-native-safe-area-context directly (see ScreenContainer).
export default function RootLayout() {
  const hydrated = useStoresHydrated();
  const signedIn = useIsSignedIn();
  // TEMP DIAG
  console.log(
    '[diag] root',
    JSON.stringify({
      hydrated,
      signedIn,
      auth: useAuthStore.persist.hasHydrated(),
      app: useAppStore.persist.hasHydrated(),
      db: useMockDatabase.persist.hasHydrated(),
    }),
  );

  useEffect(() => {
    if (hydrated)
      SplashScreen.hideAsync()
        .then(() => console.log('[diag] splash hidden')) // TEMP DIAG
        .catch((e: unknown) => console.log('[diag] splash hide error', String(e))); // TEMP DIAG
  }, [hydrated]);

  if (!hydrated) return null;

  return (
    <QueryClientProvider client={queryClient}>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerShown: false,
          contentStyle: { backgroundColor: theme.colors.background },
          animation: 'default',
          headerStyle: { backgroundColor: theme.colors.surface },
          headerTintColor: theme.colors.primary,
          headerTitleStyle: {
            color: theme.colors.textPrimary,
            fontWeight: theme.fontWeights.semibold,
          },
          headerShadowVisible: false,
          headerBackButtonDisplayMode: 'minimal',
        }}
      >
        {/* When a guard flips (sign-in or sign-out), `redirectTo` swaps the blocked screen for
            the named route in the same render. Without it, the router falls back to the anchor
            (index), whose <Redirect> is dropped during the guard's reset: a blank page. */}
        <Stack.Protected guard={!signedIn} redirectTo={{ name: '(tabs)' }}>
          <Stack.Screen name="(auth)/login" />
        </Stack.Protected>

        <Stack.Protected guard={signedIn} redirectTo={{ name: '(auth)/login' }}>
          <Stack.Screen name="(tabs)" options={{ gestureEnabled: false }} />
          {/* "/" on a cold start: redirects a signed-in session to /home. */}
          <Stack.Screen name="index" />
          <Stack.Screen
            name="planned-work/new"
            options={{ ...detailHeader, title: 'Planned Work' }}
          />
          <Stack.Screen
            name="incidents/new"
            options={{ ...detailHeader, title: 'Report Incident' }}
          />
          <Stack.Screen name="incidents/[id]" options={{ ...detailHeader, title: 'Incident' }} />
          <Stack.Screen
            name="verification/index"
            options={{ ...detailHeader, title: 'Verification Requests' }}
          />
          <Stack.Screen
            name="verification/[id]"
            options={{ ...detailHeader, title: 'Verification' }}
          />
          <Stack.Screen name="analysis/[id]" options={{ ...detailHeader, title: 'AI Analysis' }} />
          <Stack.Screen
            name="action-plans/index"
            options={{ ...detailHeader, title: 'Action Plans' }}
          />
          <Stack.Screen
            name="action-plans/[id]"
            options={{ ...detailHeader, title: 'Action Plan' }}
          />
          <Stack.Screen
            name="task-details/[id]/index"
            options={{ ...detailHeader, title: 'Task' }}
          />
          <Stack.Screen
            name="task-details/[id]/update"
            options={{ ...detailHeader, title: 'Update Work' }}
          />
          <Stack.Screen
            name="notification-details/[id]"
            options={{ ...detailHeader, title: 'Notification' }}
          />
          <Stack.Screen name="history/index" options={{ ...detailHeader, title: 'Work History' }} />
        </Stack.Protected>
      </Stack>
    </QueryClientProvider>
  );
}
