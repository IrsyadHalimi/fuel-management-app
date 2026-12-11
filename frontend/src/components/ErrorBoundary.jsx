import { Component } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { Button, Heading, Icon, Surface, Text } from './atoms';

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      message: error?.message || 'An unexpected rendering error occurred.',
    };
  }

  componentDidCatch(error, info) {
    console.error('UI ErrorBoundary caught:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-canvas flex items-center justify-center p-6">
          <Surface elevation="md" className="w-full max-w-[460px] p-6 sm:p-8 flex flex-col gap-4">
            <div className="w-full h-[3px] bg-danger -mt-6 sm:-mt-8 mb-1" />
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-danger-soft text-danger flex items-center justify-center shrink-0">
                <Icon as={AlertTriangle} size="md" />
              </div>
              <div>
                <Heading as="h1" size="lg">
                  Something Went Wrong
                </Heading>
                <Text size="sm" tone="muted">
                  The page encountered an unexpected error.
                </Text>
              </div>
            </div>
            <div className="bg-canvas p-3.5 text-[12px] text-ink-secondary break-words">
              {this.state.message}
            </div>
            <div className="flex justify-end gap-2">
              <Button
                variant="primary"
                leftIcon={<Icon as={RefreshCw} size="sm" />}
                onClick={() => window.location.reload()}
              >
                Reload Workspace
              </Button>
            </div>
          </Surface>
        </div>
      );
    }
    return this.props.children;
  }
}
