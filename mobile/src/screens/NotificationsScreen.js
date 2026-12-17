import React, { useCallback, useEffect, useState } from "react";
import {
  FlatList,
  RefreshControl,
  StyleSheet,
  TouchableOpacity,
  View,
} from "react-native";
import { Text } from "../theme/Typography";
import { Ionicons } from "@expo/vector-icons";
import { apiRequest } from "../config/api";
import { useAuth } from "../context/AuthContext";
import SkeletonCard from "../components/SkeletonCard";
import { COLORS, RADIUS, TABULAR_NUMS, TYPOGRAPHY } from "../theme/tokens";

export default function NotificationsScreen() {
  const { user } = useAuth();
  const [items, setItems] = useState([]);
  const [refreshing, setRefreshing] = useState(false);

  const driverId = user?.tai_xe_id || user?.id;

  const loadNotifications = useCallback(async () => {
    if (!driverId) return;
    setRefreshing(true);
    try {
      const res = await apiRequest(`/api/driver/notifications/${driverId}`);
      if (res.data?.success && Array.isArray(res.data.data)) {
        setItems(res.data.data);
      }
    } catch (e) {
      console.warn("Load notifications error:", e);
    } finally {
      setRefreshing(false);
    }
  }, [driverId]);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  async function markAsRead(noteId) {
    try {
      const res = await apiRequest(`/driver/read-note/${noteId}`, {
        method: "POST",
      });
      if (res.data?.success) {
        setItems((prev) =>
          prev.map((item) => (item.id === noteId ? { ...item, da_doc: true } : item))
        );
      }
    } catch (e) {
      console.warn("Mark read error:", e);
    }
  }

  return (
    <View style={styles.container}>
      <Text style={styles.header} accessibilityRole="header">Thông báo từ quản lý</Text>
      <FlatList
        data={items}
        keyExtractor={(item, idx) => String(item.id || idx)}
        refreshControl={
          <RefreshControl
            refreshing={refreshing}
            onRefresh={loadNotifications}
            tintColor={COLORS.primary}
          />
        }
        contentContainerStyle={styles.list}
        ListEmptyComponent={
          refreshing ? (
            <View style={styles.skeletons}>
              <SkeletonCard height={104} />
              <SkeletonCard height={104} />
            </View>
          ) : (
            <View style={styles.empty}>
              <Ionicons name="notifications-outline" size={32} color={COLORS.textMuted} />
              <Text style={styles.emptyText}>Chưa có thông báo nào.</Text>
            </View>
          )
        }
        renderItem={({ item }) => {
          const isRead = Boolean(item.da_doc);
          return (
            <View style={[styles.card, !isRead && styles.unreadCard]}>
              <View style={styles.messageRow}>
                <View style={[styles.icon, !isRead && styles.unreadIcon]}>
                  <Ionicons
                    name={isRead ? "checkmark-circle-outline" : "notifications-outline"}
                    size={20}
                    color={isRead ? COLORS.safe : COLORS.info}
                  />
                </View>
                <View style={styles.message}>
                  <Text style={[styles.status, !isRead && styles.unreadStatus]}>{isRead ? "Đã đọc" : "Chưa đọc"}</Text>
                  <Text style={styles.content}>{item.noi_dung || ""}</Text>
                </View>
              </View>
              <View style={styles.footer}>
                <Text style={styles.time}>{item.thoi_gian || ""}</Text>
                {!isRead && (
                  <TouchableOpacity
                    style={styles.readBtn}
                    onPress={() => markAsRead(item.id)}
                    accessibilityRole="button"
                  >
                    <Ionicons name="checkmark-outline" size={18} color={COLORS.textPrimary} />
                    <Text style={styles.readBtnText}>Đánh dấu đã đọc</Text>
                  </TouchableOpacity>
                )}
              </View>
            </View>
          );
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: COLORS.bgCanvas, paddingHorizontal: 16, paddingTop: 20 },
  header: { color: COLORS.textPrimary, ...TYPOGRAPHY.pageTitle, marginBottom: 14 },
  list: { gap: 12, paddingBottom: 30 },
  skeletons: { gap: 12 },
  empty: { alignItems: "center", gap: 10, padding: 24, borderRadius: RADIUS.card, backgroundColor: COLORS.surfaceCard, borderWidth: 1, borderColor: COLORS.borderSubtle },
  emptyText: { color: COLORS.textMuted, ...TYPOGRAPHY.body, textAlign: "center" },
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    padding: 16,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
  },
  unreadCard: {
    borderStartWidth: 3,
    borderStartColor: COLORS.primary,
  },
  messageRow: { flexDirection: "row", alignItems: "flex-start", gap: 12 },
  message: { flex: 1, minWidth: 0, gap: 4 },
  icon: { width: 40, height: 40, backgroundColor: COLORS.surfaceElevated, borderRadius: RADIUS.input, alignItems: "center", justifyContent: "center" },
  unreadIcon: { backgroundColor: COLORS.primaryTint },
  status: { color: COLORS.safe, fontSize: 12, lineHeight: 18, fontWeight: "700" },
  unreadStatus: { color: COLORS.info },
  content: { color: COLORS.textPrimary, fontSize: 16, lineHeight: 24 },
  footer: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 8,
    marginTop: 12,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: COLORS.borderSubtle,
  },
  time: { ...TABULAR_NUMS, color: COLORS.textMuted, fontSize: 14, lineHeight: 20, flexShrink: 1 },
  readBtn: {
    minHeight: 48,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    backgroundColor: COLORS.primaryDark,
    paddingHorizontal: 10,
    paddingVertical: 8,
    borderRadius: RADIUS.button,
  },
  readBtnText: { color: COLORS.textPrimary, fontSize: 14, lineHeight: 20, fontWeight: "700", flexShrink: 1 },
});
