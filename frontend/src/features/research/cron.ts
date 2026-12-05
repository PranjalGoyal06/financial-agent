export const DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
export type Freq = "weekdays" | "daily" | "weekly" | "monthly" | "custom";

/** Build a 5-field cron expression and a plain description from the form. */
export function buildCron(
  freq: Freq,
  time: string,
  day: number,
  custom: string,
): { cron: string; text: string; valid: boolean } {
  const [h, m] = time.split(":").map(Number);
  const at = `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
  switch (freq) {
    case "weekdays":
      return { cron: `${m} ${h} * * 1-5`, text: `Weekdays at ${at}`, valid: true };
    case "daily":
      return { cron: `${m} ${h} * * *`, text: `Every day at ${at}`, valid: true };
    case "weekly":
      return { cron: `${m} ${h} * * ${day}`, text: `Every ${DAYS[day]} at ${at}`, valid: true };
    case "monthly":
      return { cron: `${m} ${h} 1 * *`, text: `The 1st of every month at ${at}`, valid: true };
    default: {
      const valid = custom.trim().split(/\s+/).length === 5;
      return {
        cron: custom.trim(),
        text: valid ? "Custom schedule" : "A cron expression has 5 fields",
        valid,
      };
    }
  }
}
