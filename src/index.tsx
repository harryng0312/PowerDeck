import {
  definePlugin,
  staticClasses,
} from "@decky/ui";
import { FaBolt } from "react-icons/fa";

import { Content } from "./components/Content";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { startDisplaySync } from "./display/start";

const index = definePlugin(() => {
  const stopDisplaySync = startDisplaySync();
  return {
    title: <div className={staticClasses.Title}>PowerDeck EX</div>,
    content: (
      <ErrorBoundary>
        <Content />
      </ErrorBoundary>
    ),
    icon: <FaBolt />,
    onDismount: stopDisplaySync,
  };
});

export default index;
