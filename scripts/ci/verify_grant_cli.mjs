// Cross-language check: verifies a grant produced by the Python issuer.
// Usage: node verify_grant_cli.mjs '<json {token, tenantId, publicKeys, now}>'
// Prints the claims on success, the rejection code on failure; exit 1 on reject.
import { verifyGrant } from "../../server/unified_office/services/opendoc-share/lib/grant.mjs";
import { StaticKeyResolver } from "../../server/unified_office/services/opendoc-share/lib/keys.mjs";

const input = JSON.parse(process.argv[2] || "{}");
try {
	const claims = await verifyGrant(input.token, {
		tenantId: input.tenantId,
		keyResolver: new StaticKeyResolver(input.publicKeys),
		now: input.now,
	});
	console.log("ACCEPTED", JSON.stringify(claims));
} catch (error) {
	console.log("REJECTED", error.code || error.message);
	process.exit(1);
}
