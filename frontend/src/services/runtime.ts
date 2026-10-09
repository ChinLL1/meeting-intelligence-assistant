import { environment, isMockMode } from '../config/environment';
import { ApiClient } from './ApiClient';
import { HttpAuthService } from './HttpAuthService';
import { HttpMeetingService } from './HttpMeetingService';
import { MockMeetingService } from './MockMeetingService';

export const apiClient = new ApiClient(environment.backendBaseUrl);
export const authService = new HttpAuthService(apiClient);
export const meetingService = isMockMode
  ? new MockMeetingService()
  : new HttpMeetingService(apiClient);
