import { toast } from 'sonner';

const withDuration = (show) => (message, options = {}) => show(message, { duration: 4000, ...options });

// One shared object, so it can be used in effect and callback dependencies.
const helpers = {
  success: withDuration(toast.success),
  error: withDuration(toast.error),
  info: withDuration(toast.info),
  loading: (message, options = {}) => toast.loading(message, options),
  promise: (promise, messages, options = {}) => toast.promise(promise, { duration: 4000, ...messages, ...options }),
  dismiss: (toastId) => toast.dismiss(toastId),
};

/**
 * Toast notification helper
 * Wrapper around Sonner for consistent notifications
 */
export const useToast = () => helpers;

export default useToast;
