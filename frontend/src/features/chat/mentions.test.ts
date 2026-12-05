import { findTrigger } from "./mentions";

describe("findTrigger", () => {
  it("finds a trigger right before the cursor", () => {
    expect(findTrigger("/comp", 5)).toEqual({ char: "/", query: "comp", start: 0 });
    expect(findTrigger("compare $TC", 11)).toEqual({ char: "$", query: "TC", start: 8 });
    expect(findTrigger("see @ban", 8)).toEqual({ char: "@", query: "ban", start: 4 });
  });
  it("ignores triggers inside words or after a space", () => {
    expect(findTrigger("a/b", 3)).toBeNull();
    expect(findTrigger("$TCS done", 9)).toBeNull();
  });
});
