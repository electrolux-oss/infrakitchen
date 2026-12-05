import { useContext, useEffect } from "react";

import { ConfigContext, PRODUCT_NAME } from "../context/ConfigContext";

export const useDocumentTitle = (title?: string) => {
  // ConfigContext already falls back to the default name; this covers use outside its provider
  const platformName = useContext(ConfigContext)?.platformName ?? PRODUCT_NAME;

  useEffect(() => {
    if (!title) return;
    const previousTitle = document.title;
    document.title = `${title} | ${platformName}`;
    return () => {
      document.title = previousTitle;
    };
  }, [title, platformName]);
};
