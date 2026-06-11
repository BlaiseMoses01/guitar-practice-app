import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { Bridge } from './bridge.js';
import { registerLibraryTools } from './tools/library.js';
import { registerPlaybackTools } from './tools/playback.js';
import { registerLoopTools } from './tools/loop.js';
import { registerMetronomeTools } from './tools/metronome.js';

// IMPORTANT: stdout belongs to the MCP stdio transport — all logging goes to stderr.

const server = new McpServer({ name: 'guitar-practice', version: '0.1.0' });
const bridge = new Bridge();
bridge.start(8765);

registerLibraryTools(server, bridge);
registerPlaybackTools(server, bridge);
registerLoopTools(server, bridge);
registerMetronomeTools(server);

await server.connect(new StdioServerTransport());
console.error('[guitar] MCP server ready (stdio)');
