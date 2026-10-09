import { createContext, type PropsWithChildren, useContext } from 'react';
import type { MeetingService } from './MeetingService';
import { meetingService as runtimeMeetingService } from './runtime';

const MeetingServiceContext = createContext<MeetingService | null>(null);

interface ServiceProviderProps extends PropsWithChildren {
  meetingService?: MeetingService;
}

export function ServiceProvider({ children, meetingService = runtimeMeetingService }: ServiceProviderProps) {
  return (
    <MeetingServiceContext.Provider value={meetingService}>
      {children}
    </MeetingServiceContext.Provider>
  );
}

export function useMeetingService(): MeetingService {
  const service = useContext(MeetingServiceContext);
  if (!service) {
    throw new Error('useMeetingService must be used inside ServiceProvider.');
  }
  return service;
}
