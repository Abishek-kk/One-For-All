import { useNavigation, usePreventRemove } from 'expo-router';
import { Alert } from 'react-native';

/** Asks before leaving a screen with unsaved form input. */
export function useDiscardGuard(
  hasUnsavedChanges: boolean,
  message = 'Your entries will be lost.',
) {
  const navigation = useNavigation();

  usePreventRemove(hasUnsavedChanges, ({ data }) => {
    Alert.alert('Discard this report?', message, [
      { text: 'Keep Editing', style: 'cancel' },
      { text: 'Discard', style: 'destructive', onPress: () => navigation.dispatch(data.action) },
    ]);
  });
}
