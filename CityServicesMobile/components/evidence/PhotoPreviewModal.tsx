import { Camera, Trash2, X } from 'lucide-react-native';
import { Image, Modal, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AppButton, AppText, IconButton } from '@/components/ui';
import { theme } from '@/theme';
import type { EvidencePhoto } from '@/types/evidence';
import { formatRelativeTime } from '@/utils/date';
import { formatFileSize } from '@/utils/photoValidation';

export interface PhotoPreviewModalProps {
  photo: EvidencePhoto | null;
  busy: boolean;
  onClose: () => void;
  onRemove: (id: string) => void;
  onRetake: (id: string) => void;
}

const BACKDROP = '#0B0F17';

export function PhotoPreviewModal({
  photo,
  busy,
  onClose,
  onRemove,
  onRetake,
}: PhotoPreviewModalProps) {
  return (
    <Modal
      visible={photo !== null}
      animationType="fade"
      onRequestClose={onClose}
      statusBarTranslucent
      navigationBarTranslucent
    >
      <SafeAreaView style={styles.root}>
        {photo ? (
          <>
            <View style={styles.topBar}>
              <View style={styles.meta}>
                <AppText variant="label" color="textInverse">
                  {photo.source === 'camera' ? 'Camera photo' : 'Gallery photo'}
                </AppText>
                <AppText variant="caption" style={styles.metaMuted}>
                  {formatRelativeTime(photo.capturedAt)}
                  {photo.fileSize !== null ? ` · ${formatFileSize(photo.fileSize)}` : ''}
                </AppText>
              </View>
              <IconButton
                icon={X}
                color="textInverse"
                accessibilityLabel="Close preview"
                onPress={onClose}
              />
            </View>

            <Image
              source={{ uri: photo.uri }}
              style={styles.image}
              resizeMode="contain"
              accessibilityIgnoresInvertColors
            />

            <View style={styles.actions}>
              <AppButton
                title="Remove"
                icon={Trash2}
                variant="outline"
                style={styles.action}
                disabled={busy}
                onPress={() => {
                  onRemove(photo.id);
                  onClose();
                }}
              />
              <AppButton
                title="Retake"
                icon={Camera}
                style={styles.action}
                loading={busy}
                onPress={() => {
                  onClose();
                  onRetake(photo.id);
                }}
              />
            </View>
          </>
        ) : null}
      </SafeAreaView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: BACKDROP,
  },
  topBar: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingLeft: theme.screenPadding,
    paddingRight: theme.spacing.sm,
    paddingVertical: theme.spacing.sm,
  },
  meta: {
    flex: 1,
  },
  metaMuted: {
    color: theme.colors.borderStrong,
  },
  image: {
    flex: 1,
    width: '100%',
  },
  actions: {
    flexDirection: 'row',
    gap: theme.spacing.md,
    padding: theme.screenPadding,
  },
  action: {
    flex: 1,
  },
});
