import React from "react";
import { ActivityIndicator, StyleSheet, View } from "react-native";
import { StatusBar } from "expo-status-bar";
import { useFonts } from "expo-font";
import { Ionicons } from "@expo/vector-icons";
import { NavigationContainer } from "@react-navigation/native";
import { createBottomTabNavigator } from "@react-navigation/bottom-tabs";
import { SafeAreaProvider, SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";

import { AuthProvider, useAuth } from "./src/context/AuthContext";
import { COLORS, RADIUS, SPACING, TYPOGRAPHY } from "./src/theme/tokens";
import { INTER_FONTS } from "./src/theme/Typography";
import LoginScreen from "./src/screens/LoginScreen";
import DashboardScreen from "./src/screens/DashboardScreen";
import AdminDriversScreen from "./src/screens/AdminDriversScreen";
import AdminOpsScreen from "./src/screens/AdminOpsScreen";
import SchedulesScreen from "./src/screens/SchedulesScreen";
import ViolationsScreen from "./src/screens/ViolationsScreen";
import ProfileScreen from "./src/screens/ProfileScreen";

const Tab = createBottomTabNavigator();
const TAB_BAR_HEIGHT = 65;

const TAB_ICONS = {
  Cabin: ["speedometer", "speedometer-outline"],
  "Lịch trình": ["calendar", "calendar-outline"],
  "An toàn": ["shield-checkmark", "shield-checkmark-outline"],
  "Điều hành": ["pulse", "pulse-outline"],
  "Đội ngũ": ["people", "people-outline"],
  "Lịch & Sự cố": ["briefcase", "briefcase-outline"],
  "Cá nhân": ["person-circle", "person-circle-outline"],
};

function AppNavigator() {
  const { user, loading } = useAuth();
  const insets = useSafeAreaInsets();
  const [fontsLoaded, fontError] = useFonts(INTER_FONTS);

  if (loading || (!fontsLoaded && !fontError)) {
    return (
      <View style={styles.loader}>
        <ActivityIndicator size="large" color={COLORS.primary} />
      </View>
    );
  }

  if (!user) {
    return <LoginScreen />;
  }

  const isDriver = user.vai_tro === "tai_xe";
  const tabBarBottomPadding = Math.max(insets.bottom, SPACING.sm);

  return (
    <NavigationContainer>
      <Tab.Navigator
        screenOptions={({ route }) => ({
          headerShown: false,
          tabBarIcon: ({ focused, color, size }) => {
            const pair = TAB_ICONS[route.name] || ["ellipse", "ellipse-outline"];
            return <Ionicons name={focused ? pair[0] : pair[1]} size={size} color={color} />;
          },
          tabBarStyle: [
            styles.tabBar,
            {
              height: TAB_BAR_HEIGHT + tabBarBottomPadding,
              paddingBottom: tabBarBottomPadding,
            },
          ],
          tabBarItemStyle: styles.tabBarItem,
          tabBarLabelStyle: styles.tabBarLabel,
          tabBarActiveBackgroundColor: COLORS.primaryTint,
          tabBarActiveTintColor: COLORS.primary,
          tabBarInactiveTintColor: COLORS.textMuted,
        })}
      >
        {isDriver ? (
          <>
            <Tab.Screen name="Cabin" component={DashboardScreen} />
            <Tab.Screen name="Lịch trình" component={SchedulesScreen} />
            <Tab.Screen name="An toàn" component={ViolationsScreen} />
            <Tab.Screen name="Cá nhân" component={ProfileScreen} />
          </>
        ) : (
          <>
            <Tab.Screen name="Điều hành" component={DashboardScreen} />
            <Tab.Screen name="Đội ngũ" component={AdminDriversScreen} />
            <Tab.Screen name="Lịch & Sự cố" component={AdminOpsScreen} />
            <Tab.Screen name="Cá nhân" component={ProfileScreen} />
          </>
        )}
      </Tab.Navigator>
    </NavigationContainer>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <AuthProvider>
        <StatusBar style="light" />
        <SafeAreaView style={styles.safeRoot} edges={["top", "left", "right"]}>
          <AppNavigator />
        </SafeAreaView>
      </AuthProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  tabBar: {
    backgroundColor: COLORS.surfaceCard,
    borderTopColor: COLORS.borderElevated,
    borderTopWidth: 1,
    paddingTop: SPACING.sm,
    paddingHorizontal: SPACING.xs,
  },
  tabBarItem: {
    minHeight: 48,
    marginHorizontal: SPACING.xs / 2,
    paddingBottom: SPACING.xs,
    borderRadius: RADIUS.button,
  },
  tabBarLabel: {
    ...TYPOGRAPHY.badge,
    fontFamily: TYPOGRAPHY.family,
    fontWeight: "600",
  },
  safeRoot: {
    flex: 1,
    backgroundColor: COLORS.bgCanvas,
  },
  loader: {
    flex: 1,
    backgroundColor: COLORS.bgCanvas,
    justifyContent: "center",
    alignItems: "center",
  },
});
