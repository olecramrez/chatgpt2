import { useEffect, useState } from 'react';

import { getBootstrap, setBootstrap, subscribeBootstrap } from './bootstrapStore';

export function useBootstrapState() {
  const [bootstrap, setBootstrapState] = useState(() => getBootstrap());

  useEffect(() => {
    return subscribeBootstrap((nextBootstrap) => {
      setBootstrapState(nextBootstrap);
    });
  }, []);

  return [bootstrap, setBootstrap];
}