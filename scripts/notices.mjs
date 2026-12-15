/** Include license text in every static distribution, even when cloned without Git metadata. */
import { readFileSync, writeFileSync } from "node:fs";
const read = (path) => readFileSync(path, "utf8");
const packages = [
  "react",
  "react-dom",
  "scheduler",
  "lucide-react",
  "pitchy",
  "fft.js",
  "@fontsource-variable/outfit",
  "@fontsource-variable/heebo",
];
const notices = packages.map((name) => {
  const dir = "node_modules/" + name + "/";
  const { version } = JSON.parse(read(dir + "package.json"));
  // fft.js publishes its MIT notice in the README.
  const license =
    name === "fft.js"
      ? read(dir + "README.md")
          .split("#### LICENSE")
          .at(-1)
      : read(dir + "LICENSE");
  return name + " " + version + "\n" + license;
});
writeFileSync(
  "dist/licenses.txt",
  [read("NOTICE"), read("LICENSE"), ...notices].join("\n\n"),
);
