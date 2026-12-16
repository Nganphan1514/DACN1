import React from "react";
import { ActivityIndicator, StyleSheet, Text, TouchableOpacity, View } from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { COLORS, RADIUS, TABULAR_NUMS } from "../theme/tokens";
import { openNavigationToStop } from "../services/locationService";

function getCategoryIcon(category) {
  if (category === "fuel") return "flame-outline";
  if (category === "rest_area") return "bed-outline";
  return "cafe-outline";
}

function getCategoryColor(category) {
  if (category === "fuel") return "#f59e0b";
  if (category === "rest_area") return "#10b981";
  return "#38bdf8";
}

export default function NearbyRestStopsCard({
  stops = [],
  gpsReady = false,
  syncing = false,
  gpsError = "",
  drowsyAlertBanner = null,
  onRefreshGps,
}) {
  return (
    <View
      style={[
        styles.card,
        drowsyAlertBanner && { borderColor: COLORS.danger, backgroundColor: "rgba(239,68,68,0.08)" },
      ]}
    >
      <View style={styles.rowBetween}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
          <Ionicons
            name="navigate-circle"
            size={18}
            color={gpsReady ? COLORS.safe : COLORS.caution}
          />
          <Text style={styles.sectionLabel}>TRẠM XĂNG & TRẠM NGHỈ GẦN ĐÂY</Text>
        </View>

        <TouchableOpacity
          style={styles.refreshBtn}
          onPress={onRefreshGps}
          disabled={syncing}
        >
          {syncing ? (
            <ActivityIndicator size="small" color={COLORS.primary} />
          ) : (
            <>
              <Ionicons name="locate" size={14} color={COLORS.primary} />
              <Text style={styles.refreshText}>Cập nhật GPS</Text>
            </>
          )}
        </TouchableOpacity>
      </View>

      {drowsyAlertBanner ? (
        <View style={styles.alertBox}>
          <Ionicons name="warning" size={18} color={COLORS.danger} />
          <Text style={styles.alertText}>{drowsyAlertBanner}</Text>
        </View>
      ) : null}

      {gpsError ? (
        <Text style={styles.errText}>{gpsError}</Text>
      ) : !stops.length ? (
        <Text style={styles.emptyText}>
          {syncing
            ? "Đang định vị GPS thật và tìm trạm xăng / trạm dừng nghỉ gần nhất..."
            : "Bấm 'Cập nhật GPS' để tìm trạm xăng và trạm dừng nghỉ gần vị trí hiện tại."}
        </Text>
      ) : (
        <View style={{ gap: 10, marginTop: 10 }}>
          {stops.slice(0, 4).map((stop, idx) => {
            const accent = getCategoryColor(stop.category);
            return (
              <View key={`${stop.name}-${idx}`} style={styles.stopRow}>
                <View style={[styles.iconBox, { backgroundColor: `${accent}20`, borderColor: `${accent}55` }]}>
                  <Ionicons name={getCategoryIcon(stop.category)} size={18} color={accent} />
                </View>

                <View style={{ flex: 1 }}>
                  <Text style={styles.stopName} numberOfLines={1}>
                    {stop.name}
                  </Text>
                  <Text style={[styles.stopMeta, TABULAR_NUMS]}>
                    {stop.category_label || "Điểm dừng"} • Cách {stop.distance_km} km
                  </Text>
                </View>

                <TouchableOpacity
                  style={styles.navBtn}
                  onPress={() => openNavigationToStop(stop)}
                >
                  <Ionicons name="arrow-redo-outline" size={14} color="#fff" />
                  <Text style={styles.navBtnText}>Chỉ đường</Text>
                </TouchableOpacity>
              </View>
            );
          })}
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: COLORS.surfaceCard,
    borderRadius: RADIUS.card,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
    padding: 16,
  },
  rowBetween: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: 8,
  },
  sectionLabel: {
    color: COLORS.textSecondary,
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 0.6,
  },
  refreshBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
    backgroundColor: COLORS.primaryTint,
  },
  refreshText: {
    color: COLORS.primary,
    fontSize: 11,
    fontWeight: "700",
  },
  alertBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginTop: 10,
    padding: 10,
    borderRadius: 12,
    backgroundColor: COLORS.dangerTint,
    borderWidth: 1,
    borderColor: COLORS.danger,
  },
  alertText: {
    color: "#fecaca",
    fontSize: 12.5,
    fontWeight: "700",
    flex: 1,
    lineHeight: 18,
  },
  errText: {
    color: COLORS.caution,
    fontSize: 12.5,
    marginTop: 10,
    lineHeight: 18,
  },
  emptyText: {
    color: COLORS.textMuted,
    fontSize: 12.5,
    marginTop: 10,
    lineHeight: 18,
  },
  stopRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    padding: 10,
    borderRadius: 14,
    backgroundColor: COLORS.bgCanvas,
    borderWidth: 1,
    borderColor: COLORS.borderSubtle,
  },
  iconBox: {
    width: 36,
    height: 36,
    borderRadius: 10,
    borderWidth: 1,
    justifyContent: "center",
    alignItems: "center",
  },
  stopName: {
    color: COLORS.textPrimary,
    fontSize: 13.5,
    fontWeight: "700",
  },
  stopMeta: {
    color: COLORS.textSecondary,
    fontSize: 11.5,
    marginTop: 2,
  },
  navBtn: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    backgroundColor: COLORS.primaryDark,
    paddingHorizontal: 10,
    paddingVertical: 7,
    borderRadius: 10,
  },
  navBtnText: {
    color: "#fff",
    fontSize: 11.5,
    fontWeight: "800",
  },
});
