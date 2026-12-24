run("message", async () => renderAchievements($("achievements"), await api("/api/social/achievements")));
