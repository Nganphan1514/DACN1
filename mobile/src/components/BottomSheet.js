import React from "react";
import {
  KeyboardAvoidingView,
  Modal,
  Platform,
  ScrollView,
  StyleSheet,
  TouchableOpacity,
  View,
} from "react-native";
import { Text } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { SafeAreaView } from "react-native-safe-area-context";
import { COLORS, RADIUS, TYPOGRAPHY } from "../theme/tokens";

export default function BottomSheet({ visible, title, subtitle, onClose, children }) {
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView
        style={styles.backdrop}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <TouchableOpacity style={styles.dismissArea} activeOpacity={1} onPress={onClose} />
        <SafeAreaView style={styles.sheet} edges={["bottom", "left", "right"]}>
          <View style={styles.handle} />
          <View style={styles.header}>
            <View style={styles.heading}>
              {title ? <Text style={styles.title} accessibilityRole="header">{title}</Text> : null}
              {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
            </View>
            <TouchableOpacity
              style={styles.closeBtn}
              accessibilityRole="button"
              accessibilityLabel="Đóng"
              onPress={onClose}
            >
              <Ionicons name="close" size={20} color={COLORS.textSecondary} />
            </TouchableOpacity>
          </View>
          <ScrollView
            style={styles.body}
            contentContainerStyle={styles.bodyContent}
            keyboardShouldPersistTaps="handled"
          >
            {children}
          </ScrollView>
        </SafeAreaView>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(3, 7, 18, 0.76)",
    justifyContent: "flex-end",
  },
  dismissArea: { flex: 1 },
  sheet: {
    alignSelf: "center",
    width: "100%",
    maxWidth: 640,
    maxHeight: "86%",
    backgroundColor: COLORS.surfaceCard,
    borderTopLeftRadius: RADIUS.sheet,
    borderTopRightRadius: RADIUS.sheet,
    borderWidth: 1,
    borderBottomWidth: 0,
    borderColor: COLORS.borderElevated,
    paddingTop: 12,
    shadowColor: "#000",
    shadowOffset: { width: 0, height: -4 },
    shadowOpacity: 0.36,
    shadowRadius: 16,
    elevation: 8,
  },
  handle: {
    width: 40,
    height: 5,
    borderRadius: RADIUS.pill,
    backgroundColor: COLORS.borderControl,
    alignSelf: "center",
    marginBottom: 12,
  },
  header: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 12,
    paddingHorizontal: 16,
    paddingBottom: 14,
    marginBottom: 14,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.borderSubtle,
  },
  heading: { flex: 1, minWidth: 0 },
  title: { color: COLORS.textPrimary, ...TYPOGRAPHY.sectionTitle },
  subtitle: { color: COLORS.textSecondary, ...TYPOGRAPHY.body, marginTop: 4 },
  closeBtn: {
    width: 48,
    height: 48,
    borderRadius: RADIUS.button,
    backgroundColor: COLORS.surfaceElevated,
    borderWidth: 1,
    borderColor: COLORS.borderElevated,
    justifyContent: "center",
    alignItems: "center",
  },
  body: { flexGrow: 0 },
  bodyContent: { paddingHorizontal: 16, paddingBottom: 20 },
});
