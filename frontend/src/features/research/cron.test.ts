import { buildCron } from "./cron";

describe("buildCron", () => {
  it("builds the preset expressions", () => {
    expect(buildCron("weekdays", "07:30", 1, "").cron).toBe("30 7 * * 1-5");
    expect(buildCron("daily", "18:05", 1, "").cron).toBe("5 18 * * *");
    expect(buildCron("weekly", "09:00", 3, "")).toMatchObject({
      cron: "0 9 * * 3",
      text: "Every Wednesday at 09:00",
    });
    expect(buildCron("monthly", "06:00", 1, "").cron).toBe("0 6 1 * *");
  });
  it("validates a custom expression's field count", () => {
    expect(buildCron("custom", "", 0, "0 7 * * *").valid).toBe(true);
    expect(buildCron("custom", "", 0, "0 7 *").valid).toBe(false);
  });
});
