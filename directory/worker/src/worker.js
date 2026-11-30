import { DurableObject } from "cloudflare:workers";
import { channelNumberKey } from "./index.js";
import { ModerationStore } from "./moderation.js";
export { default } from "./index.js";

// Membership survives a failed probe. Health observations are fenced so a slow
// response from an obsolete tunnel cannot mark its replacement offline.
export class StudioIndex extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.storage = ctx.storage;
    this.sql = ctx.storage.sql;
    this.moderation = new ModerationStore(ctx.storage);
    this.sql.exec("CREATE TABLE IF NOT EXISTS studios (key TEXT PRIMARY KEY, due INTEGER NOT NULL, seen INTEGER NOT NULL, misses INTEGER NOT NULL)");
    this.sql.exec("CREATE INDEX IF NOT EXISTS studios_due ON studios(due, key)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS migration (id INTEGER PRIMARY KEY, retry INTEGER)");
    this.sql.exec(`CREATE TABLE IF NOT EXISTS profiles (
      key TEXT PRIMARY KEY, slug TEXT UNIQUE, profile TEXT NOT NULL, generation TEXT NOT NULL,
      heartbeat INTEGER NOT NULL DEFAULT 0, reported TEXT NOT NULL DEFAULT 'standby',
      first_failure INTEGER NOT NULL DEFAULT 0, reachable INTEGER NOT NULL DEFAULT 0
    )`);
    this.sql.exec("CREATE TABLE IF NOT EXISTS removed (key TEXT PRIMARY KEY, at INTEGER NOT NULL)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS registry_import (id INTEGER PRIMARY KEY, cursor TEXT, due INTEGER NOT NULL)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS channel_numbers (key TEXT NOT NULL, channel_id TEXT NOT NULL, number TEXT NOT NULL, PRIMARY KEY(key,channel_id,number))");
    this.sql.exec("CREATE INDEX IF NOT EXISTS channel_number_lookup ON channel_numbers(number)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS automatic_channel_numbers (key TEXT NOT NULL, channel_id TEXT NOT NULL, number TEXT NOT NULL, PRIMARY KEY(key,channel_id))");
    this.sql.exec("CREATE TABLE IF NOT EXISTS channel_number_activity (key TEXT NOT NULL, channel_id TEXT NOT NULL, number TEXT NOT NULL, last_online INTEGER NOT NULL, PRIMARY KEY(key,channel_id,number))");
    // Existing claims get a full grace period when their prior activity is unknown.
    this.sql.exec("INSERT OR IGNORE INTO channel_number_activity SELECT key,channel_id,number,? FROM channel_numbers", Math.floor(Date.now()/1000));
    this.sql.exec("CREATE TABLE IF NOT EXISTS managed_channel_numbers (key TEXT PRIMARY KEY)");
    this.sql.exec("CREATE TABLE IF NOT EXISTS studio_contacts (creator TEXT PRIMARY KEY, version TEXT NOT NULL, version_at INTEGER NOT NULL, at INTEGER NOT NULL)");
    this.storage.transactionSync(() => {
      if (this.sql.exec("SELECT 1 FROM migration WHERE id=2").toArray().length) return;
      for (const row of this.sql.exec("SELECT key,profile FROM profiles").toArray())
        this.rememberLegacyNumbers(row.key, JSON.parse(row.profile).channel_inventory);
      this.sql.exec("INSERT INTO migration VALUES(2,0)");
    });
    // Preserve ordinary existing numbers; replace oversized manual numbers once.
    this.expireChannelNumbers();
    const oversized = new Map();
    for (const row of this.sql.exec(`SELECT n.key,n.channel_id,n.number FROM channel_numbers n
      LEFT JOIN automatic_channel_numbers a ON a.key=n.key AND a.channel_id=n.channel_id
      WHERE a.channel_id IS NULL`).toArray()) {
      if (!/^[1-9][0-9]{0,2}$/.test(row.number)) {
        if (!oversized.has(row.key)) oversized.set(row.key, []);
        oversized.get(row.key).push({id:row.channel_id});
      }
    }
    for (const [key, channels] of oversized) this.allocateChannelNumbers(key, channels);
  }

  moderationSnapshot(now) { return this.moderation.snapshot(now); }
  moderationActive(now) { return this.moderation.active(now); }
  moderationAct(body,now) {
    return this.storage.transactionSync(()=>{
      const key='creator:'+body.creator, result=this.moderation.act(body,now,this.get(key));
      if(body.action==='remove') {
        if(body.channel){
          this.sql.exec('DELETE FROM channel_numbers WHERE key=? AND channel_id=?',key,body.channel);
          this.sql.exec('DELETE FROM channel_number_activity WHERE key=? AND channel_id=?',key,body.channel);
        }else{
          this.sql.exec('DELETE FROM channel_numbers WHERE key=?',key);
          this.sql.exec('DELETE FROM channel_number_activity WHERE key=?',key);
        }
        this.sql.exec('INSERT OR IGNORE INTO managed_channel_numbers VALUES(?)',key);
      }
      return result;
    });
  }
  moderationPin(body,now) { return this.moderation.pin(body,now); }
  creatorNotices(id,now) { return this.moderation.notices(id,now); }
  securityConnection(id,ip,now) { return this.moderation.connection(id,ip,now); }
  securityConnections(id,now) { return this.moderation.connections(id,now); }
  studioContact(id,version,now) {
    const current=this.sql.exec('SELECT * FROM studio_contacts WHERE creator=?',id).toArray()[0];
    if(current&&current.at>now-30&&(!version||version===current.version))return;
    this.sql.exec(`INSERT INTO studio_contacts VALUES(?,?,?,?) ON CONFLICT(creator) DO UPDATE SET
      version=CASE WHEN excluded.version!='' THEN excluded.version ELSE version END,
      version_at=CASE WHEN excluded.version!='' THEN excluded.version_at ELSE version_at END,at=excluded.at`,id,version,version?now:0,now);
  }
  studioContacts() {
    return this.sql.exec(`SELECT substr(p.key,9) AS creator,c.version,c.version_at,
      MAX(COALESCE(c.at,0),COALESCE(s.at,0)) AS at FROM profiles p
      LEFT JOIN studio_contacts c ON p.key='creator:'||c.creator
      LEFT JOIN security_connections s ON p.key='creator:'||s.creator`).toArray();
  }
  archiveListing(key,generation,now) {
    return this.storage.transactionSync(()=>{
      const row=this.sql.exec('SELECT p.profile,p.generation,p.heartbeat,s.seen FROM profiles p JOIN studios s USING(key) WHERE p.key=?',key).toArray()[0];
      if(!row||row.generation!==generation)return 'changed';
      const profile=JSON.parse(row.profile),contact=this.sql.exec('SELECT at FROM studio_contacts WHERE creator=?',profile.id).toArray()[0];
      const security=this.moderation.connections(profile.id,now)[0];
      if(Math.max(row.heartbeat,row.seen,contact?.at||0,security?.at||0)>now-360)return 'active';
      profile.listing_archived_at=now;profile.channel_inventory=[];
      this.sql.exec('UPDATE profiles SET profile=?,generation=?,reachable=0 WHERE key=?',JSON.stringify(profile),crypto.randomUUID(),key);
      this.sql.exec('DELETE FROM channel_numbers WHERE key=?',key);
      this.sql.exec('DELETE FROM channel_number_activity WHERE key=?',key);
      this.moderation.audit({kind:'directory',creator:profile.id,action:'listing_archived',reason:'Inactive public listing archived. Studio identity, key and relay slot retained; a successful publication restores the listing.'},now);
      return 'ok';
    });
  }
  relayAcknowledge(body,now) { return this.moderation.acknowledge(body,now); }
  recordOwnerOperation(body,now) { this.moderation.audit(body,now);return {ok:true}; }

  rememberLegacyNumbers(key, inventory) {
    if (!Array.isArray(inventory) || this.sql.exec("SELECT 1 FROM managed_channel_numbers WHERE key=?", key).toArray().length) return;
    for (const channel of inventory) {
      const number = channelNumberKey(channel.number);
      if (number && number.length <= 12) {
        // A previously expired legacy channel cannot silently reclaim a released slot.
        if (this.sql.exec("SELECT 1 FROM channel_number_activity WHERE key=? AND channel_id=? AND number=? AND last_online<=?", key, channel.id, number, Math.floor(Date.now()/1000)-7*86400).toArray().length) continue;
        this.sql.exec("INSERT OR IGNORE INTO channel_numbers VALUES(?,?,?)", key, channel.id, number);
        this.sql.exec("INSERT OR IGNORE INTO channel_number_activity SELECT key,channel_id,number,? FROM channel_numbers WHERE key=? AND channel_id=? AND number=?", Math.floor(Date.now()/1000), key, channel.id, number);
      }
    }
  }

  async recordAlphaHealth(report) {
    const now = Math.floor(Date.now() / 1000), hour = now - now % 3600;
    const accepted = this.storage.transactionSync(() => {
      this.sql.exec("CREATE TABLE IF NOT EXISTS alpha_health (id TEXT PRIMARY KEY, received INTEGER NOT NULL, payload TEXT NOT NULL)");
      this.sql.exec("CREATE INDEX IF NOT EXISTS alpha_health_received ON alpha_health(received)");
      this.sql.exec("DELETE FROM alpha_health WHERE received < ?", now - 14 * 86400);
      const {count} = this.sql.exec("SELECT COUNT(*) AS count FROM alpha_health WHERE received >= ?", hour).one();
      if (count >= 400) return false;
      this.sql.exec("INSERT INTO alpha_health VALUES (?,?,?)", crypto.randomUUID(), now, JSON.stringify(report));
      return true;
    });
    if (accepted && await this.storage.getAlarm() === null) await this.storage.setAlarm((now + 14 * 86400) * 1000);
    return accepted;
  }

  async alarm() {
    const now = Math.floor(Date.now() / 1000);
    this.sql.exec("DELETE FROM alpha_health WHERE received <= ?", now - 14 * 86400);
    const {oldest} = this.sql.exec("SELECT MIN(received) AS oldest FROM alpha_health").one();
    if (oldest !== null) await this.storage.setAlarm((oldest + 14 * 86400) * 1000);
  }

  expireChannelNumbers(now = Math.floor(Date.now()/1000)) {
    this.sql.exec(`DELETE FROM channel_numbers WHERE EXISTS (
      SELECT 1 FROM channel_number_activity a WHERE a.key=channel_numbers.key
      AND a.channel_id=channel_numbers.channel_id AND a.number=channel_numbers.number AND a.last_online<=?)`, now-7*86400);
    this.sql.exec(`DELETE FROM channel_number_activity WHERE key NOT IN (SELECT key FROM profiles)
      AND NOT EXISTS (SELECT 1 FROM channel_numbers n WHERE n.key=channel_number_activity.key AND n.channel_id=channel_number_activity.channel_id)`);
    this.sql.exec(`DELETE FROM automatic_channel_numbers WHERE key NOT IN (SELECT key FROM profiles)
      AND NOT EXISTS (SELECT 1 FROM channel_numbers n WHERE n.key=automatic_channel_numbers.key AND n.channel_id=automatic_channel_numbers.channel_id)`);
  }

  channelNumberAvailable(number, key = "", channelId = "") {
    this.expireChannelNumbers();
    // Editing a retained claim follows the same grandfathering rule as save.
    if (this.sql.exec("SELECT 1 FROM channel_numbers WHERE key=? AND channel_id=? AND number=? LIMIT 1", key, channelId, number).toArray().length) return true;
    return !this.sql.exec("SELECT 1 FROM channel_numbers WHERE number=? LIMIT 1", number).toArray().length;
  }

  channelNumberOwner(number) {
    this.expireChannelNumbers();
    return Boolean(this.sql.exec("SELECT 1 FROM channel_numbers WHERE number=? LIMIT 1", number).toArray().length);
  }

  assignedChannelNumbers(key) {
    return this.sql.exec("SELECT channel_id AS id,number FROM channel_numbers WHERE key=? ORDER BY CAST(number AS INTEGER),number",key).toArray().map(c=>({id:c.id,number:c.number}));
  }

  canonicalNumbers(profile,key) {
    const assignments=this.assignedChannelNumbers(key), numbers=new Map(assignments.map(c=>[c.id,c.number]));
    profile.channel_numbers=assignments;
    if(Array.isArray(profile.channel_inventory))profile.channel_inventory=profile.channel_inventory.map(c=>numbers.has(c.id)?{...c,number:numbers.get(c.id)}:c);
    return profile;
  }

  allocateChannelNumbers(key,channels,reorder=false,pending=false) {
    return this.storage.transactionSync(()=>this.allocateAutomaticNumbers(key,channels,reorder,pending));
  }

  allocateAutomaticNumbers(key,channels,reorder=false,pending=false) {
    this.expireChannelNumbers();
    const all=this.sql.exec("SELECT key,channel_id,number FROM channel_numbers").toArray();
    const existingIds=new Set(all.filter(c=>c.key===key).map(c=>c.channel_id));
    if(pending&&!this.get(key)){
      if(existingIds.size+channels.filter(c=>!existingIds.has(c.id)).length>32)throw new Error('Publish this Studio before reserving more channel numbers.');
      if(!existingIds.size&&new Set(all.map(c=>c.key)).size>=4096)throw new Error('Directory registration capacity reached.');
    }
    const ids=new Set(channels.map(c=>c.id));
    if(ids.size!==channels.length||ids.size>1024)throw new Error('Invalid automatic channel list.');
    const own=new Map(), used=new Set(all.map(c=>c.number));
    const automatic=new Map(this.sql.exec("SELECT channel_id,number FROM automatic_channel_numbers WHERE key=?",key).toArray().map(c=>[c.channel_id,c.number]));
    for(const row of all.filter(c=>c.key===key&&ids.has(c.channel_id))) {
      const other=all.some(c=>c.number===row.number&&(c.key!==key||c.channel_id!==row.channel_id));
      if(!other&&(/^[1-9][0-9]{0,2}$/.test(row.number)||automatic.get(row.channel_id)===row.number))own.set(row.channel_id,row.number);
      else if(!other)used.delete(row.number);
    }
    let next=1;
    const assignments=channels.map(c=>{
      let number=own.get(c.id);
      if(!number){while(used.has(String(next)))next++;number=String(next++);used.add(number);}
      return {id:c.id,number};
    });
    if(reorder){const slots=assignments.map(c=>c.number).sort((a,b)=>Number(a)-Number(b));assignments.forEach((c,i)=>c.number=slots[i]);}
    const now=Math.floor(Date.now()/1000);
    for(const channel of assignments) {
      const activity=this.sql.exec("SELECT MAX(last_online) AS at FROM channel_number_activity WHERE key=? AND channel_id=?",key,channel.id).one().at;
      this.sql.exec("DELETE FROM channel_numbers WHERE key=? AND channel_id=?",key,channel.id);
      this.sql.exec("DELETE FROM channel_number_activity WHERE key=? AND channel_id=?",key,channel.id);
      this.sql.exec("INSERT INTO channel_numbers VALUES(?,?,?)",key,channel.id,channel.number);
      this.sql.exec("INSERT INTO channel_number_activity VALUES(?,?,?,?)",key,channel.id,channel.number,activity??(pending&&!this.get(key)?now-7*86400+600:now));
      this.sql.exec("INSERT OR REPLACE INTO automatic_channel_numbers VALUES(?,?,?)",key,channel.id,channel.number);
    }
    const profile=this.get(key);
    if(profile)this.sql.exec("UPDATE profiles SET profile=?,generation=? WHERE key=?",JSON.stringify(this.canonicalNumbers(profile,key)),crypto.randomUUID(),key);
    return assignments;
  }

  applyChannelNumbers(key, channels, mode) {
    const automatic=new Set(this.sql.exec("SELECT channel_id FROM automatic_channel_numbers WHERE key=?",key).toArray().map(c=>c.channel_id));
    if(channels.some(c=>automatic.has(c.id))){
      const assigned=new Map(this.allocateAutomaticNumbers(key,channels.filter(c=>automatic.has(c.id))).map(c=>[c.id,c.number]));
      channels=channels.map(c=>assigned.has(c.id)?{...c,number:assigned.get(c.id)}:c);
    }
    this.expireChannelNumbers();
    const own = new Set(this.sql.exec("SELECT channel_id,number FROM channel_numbers WHERE key=?", key).toArray()
      .map(row => JSON.stringify([row.channel_id,row.number])));
    const incoming = new Set();
    for (const channel of channels) {
      if (!own.has(JSON.stringify([channel.id,channel.number])) &&
          (incoming.has(channel.number) || this.channelNumberOwner(channel.number))) return "number:" + channel.number;
      incoming.add(channel.number);
    }
    if (mode === "sync") this.sql.exec("DELETE FROM channel_numbers WHERE key=?", key);
    for (const channel of channels) {
      this.sql.exec("INSERT OR IGNORE INTO channel_numbers VALUES(?,?,?)", key, channel.id, channel.number);
      // Sync/upgrade retries preserve activity; only a verified online probe renews it.
      if (!own.has(JSON.stringify([channel.id,channel.number])))
        this.sql.exec("INSERT OR REPLACE INTO channel_number_activity VALUES(?,?,?,?)", key, channel.id, channel.number, Math.floor(Date.now()/1000));
      else this.sql.exec("INSERT OR IGNORE INTO channel_number_activity VALUES(?,?,?,?)", key, channel.id, channel.number, Math.floor(Date.now()/1000));
    }
    this.sql.exec(`DELETE FROM channel_number_activity WHERE key=? AND NOT EXISTS (
      SELECT 1 FROM channel_numbers n WHERE n.key=channel_number_activity.key AND n.channel_id=channel_number_activity.channel_id AND n.number=channel_number_activity.number)`, key);
    this.sql.exec("INSERT OR IGNORE INTO managed_channel_numbers VALUES(?)", key);
    if(mode==='sync')this.sql.exec(`DELETE FROM automatic_channel_numbers WHERE key=? AND channel_id NOT IN (SELECT channel_id FROM channel_numbers WHERE key=?)`,key,key);
    return "ok";
  }

  channelNumbers(key, channels, mode) {
    return this.storage.transactionSync(() => {
      const profile = this.get(key);
      if (!profile) return "missing";
      const result = this.applyChannelNumbers(key, channels, mode);
      if (result === "ok" && mode === "sync" && Array.isArray(profile.channel_inventory)) {
        const ids = new Set(channels.map(channel => channel.id));
        profile.channel_inventory = profile.channel_inventory.filter(channel => ids.has(channel.id));
        this.sql.exec("UPDATE profiles SET profile=?,generation=? WHERE key=?", JSON.stringify(this.canonicalNumbers(profile,key)), crypto.randomUUID(), key);
      }
      return result;
    });
  }

  // All methods are synchronous SQLite transactions within this object.
  get(key, withGeneration = false) {
    const row = this.sql.exec("SELECT profile,generation FROM profiles WHERE key=?", key).toArray()[0];
    if (!row) return null;
    const profile = JSON.parse(row.profile);
    return withGeneration ? {profile, generation:row.generation} : profile;
  }

  put(profile, now, reachable, creating, expectedGeneration, numbers = null) {
    return this.storage.transactionSync(() => this.writeProfile(profile, now, reachable, creating, expectedGeneration, numbers));
  }

  writeProfile(profile, now, reachable, creating, expectedGeneration, numbers) {
    const key = "creator:" + profile.id;
    const existing = this.get(key, true);
    if (existing && creating) return existing.profile.key_hash === profile.key_hash ? "replay" : "conflict";
    if (!existing && !creating) return "missing";
    if(!existing&&this.sql.exec('SELECT COUNT(*) AS n FROM profiles').one().n>=4096)throw new Error('Directory registration capacity reached. Existing Studios remain available; contact support.');
    if (expectedGeneration && existing?.generation !== expectedGeneration) return "changed";
    const owner = this.sql.exec("SELECT key FROM profiles WHERE slug=?", profile.slug).toArray()[0];
    if (owner && owner.key !== key) return "conflict";
    if (numbers) {
      const result = this.applyChannelNumbers(key, numbers, "sync");
      if (result !== "ok") return result;
    } else {
      this.rememberLegacyNumbers(key, profile.channel_inventory);
    }
    if(reachable)delete profile.listing_archived_at;
    const encoded = JSON.stringify(this.canonicalNumbers(profile,key));
    const routeChanged = existing && ["guide_url", "status_url", "playlist_url", "vault_url"]
      .some(field => profile[field] !== existing.profile[field]);
    this.sql.exec(`INSERT INTO profiles(key,slug,profile,generation,reachable) VALUES(?,?,?,?,?)
      ON CONFLICT(key) DO UPDATE SET slug=excluded.slug, profile=excluded.profile,
        generation=excluded.generation, reachable=excluded.reachable, first_failure=0,
        heartbeat=CASE WHEN ? OR reported='offline' THEN 0 ELSE heartbeat END,
        reported=CASE WHEN ? OR reported='offline' THEN 'standby' ELSE reported END`,
      key, profile.slug, encoded, crypto.randomUUID(), +reachable, Number(Boolean(routeChanged)), Number(Boolean(routeChanged)));
    this.sql.exec(`INSERT INTO studios VALUES(?,?,?,0) ON CONFLICT(key)
      DO UPDATE SET due=excluded.due,seen=excluded.seen,misses=0`, key, now, reachable ? now : 0);
    return "ok";
  }

  importProfile(profile, now) {
    // Only keys in the membership index may be imported. A concurrent DELETE
    // removes that key before a late probe or KV read can restore the studio.
    const key = "creator:" + profile.id;
    if (!this.sql.exec("SELECT 1 FROM studios WHERE key=?", key).toArray().length || this.get(key)) return;
    this.put(profile, now, Boolean(profile.online), true);
  }

  remove(key) {
    this.sql.exec("DELETE FROM channel_numbers WHERE key=?", key);
    this.sql.exec("DELETE FROM managed_channel_numbers WHERE key=?", key);
    this.sql.exec("DELETE FROM channel_number_activity WHERE key=?", key);
    this.sql.exec("DELETE FROM profiles WHERE key=?", key);
    this.sql.exec("DELETE FROM studios WHERE key=?", key);
    this.sql.exec("DELETE FROM studio_contacts WHERE creator=?", key.slice(8));
    this.sql.exec("INSERT OR REPLACE INTO removed SELECT ?,? WHERE NOT EXISTS(SELECT 1 FROM registry_import WHERE id=1 AND cursor IS NULL)", key, Math.floor(Date.now()/1000));
  }

  entries() {
    const rows = this.sql.exec(`SELECT s.key,s.seen,s.misses,p.profile,p.heartbeat,p.reported,p.reachable,p.first_failure
      FROM studios s LEFT JOIN profiles p ON p.key=s.key ORDER BY s.key`).toArray();
    const migrated = Boolean(this.sql.exec("SELECT 1 FROM registry_import WHERE id=1 AND cursor IS NULL").toArray().length);
    return {rows, migrated};
  }

  // A new bounded pass imports KV registrations that older versions dropped
  // from the probe index after 30 days. The cursor advances only after success.
  claimImport(now) {
    const row = this.sql.exec("SELECT cursor,due FROM registry_import WHERE id=1").toArray()[0];
    if (row && (row.cursor === null || row.due > now)) return null;
    const cursor = row?.cursor || "";
    this.sql.exec("INSERT OR REPLACE INTO registry_import VALUES (1,?,?)", cursor, now + 300);
    return cursor;
  }

  importLegacy(keys, cursor, now) {
    for (const key of keys) this.sql.exec(`INSERT OR IGNORE INTO studios
      SELECT ?,0,?,0 WHERE NOT EXISTS(SELECT 1 FROM removed WHERE key=?)`, key, now, key);
    this.sql.exec("INSERT OR REPLACE INTO registry_import VALUES (1,?,?)", cursor, now);
    if (cursor === null) this.sql.exec("DELETE FROM removed");
  }

  // An operator can explicitly freeze publication and prepare a KV snapshot
  // for a downgrade. Normal alpha operation never writes heartbeats to KV.
  rollbackBatch(after, limit) {
    return this.sql.exec("SELECT key,profile FROM profiles WHERE key>? ORDER BY key LIMIT ?", after, limit).toArray();
  }

  unresolved(key, now) {
    // A legacy key can have no value during KV propagation. Only prune an
    // orphan index pointer after a month and once the initial import finished.
    this.sql.exec(`UPDATE studios SET due=? WHERE key=? AND NOT EXISTS
      (SELECT 1 FROM profiles WHERE key=studios.key)`, now + 3600, key);
    this.sql.exec(`DELETE FROM studios WHERE key=? AND seen<? AND NOT EXISTS
      (SELECT 1 FROM profiles WHERE key=studios.key) AND EXISTS
      (SELECT 1 FROM registry_import WHERE id=1 AND cursor IS NULL)`, key, now-30*86400);
  }

  heartbeat(key, now, state) {
    this.sql.exec(`UPDATE profiles SET heartbeat=?,reported=? WHERE key=?`, now, state, key);
    // Wake a long-offline route for a probe as soon as its Creator returns.
    this.sql.exec("UPDATE studios SET due=MIN(due,?) WHERE key=? AND misses>0", now, key);
  }

  due(now, limit) {
    this.expireChannelNumbers(now);
    const rows = this.sql.exec(`SELECT s.key,p.generation FROM studios s LEFT JOIN profiles p
      ON p.key=s.key WHERE due<=? ORDER BY due,s.key LIMIT ?`, now, limit).toArray();
    for (const {key} of rows) this.sql.exec("UPDATE studios SET due=? WHERE key=?", now+120, key);
    return rows;
  }

  checked(key, generation, healthy, observed, now) {
    const row = this.sql.exec("SELECT generation,profile FROM profiles WHERE key=?", key).toArray()[0];
    if (!row || row.generation !== generation) return;
    const profile = JSON.parse(row.profile);
    if(this.moderation.active(now).some(r=>r.creator===profile.id&&!r.channel))return;
    if (observed.version) profile.creator_version = observed.version;
    if (observed.cinemaProtocol) profile.cinema_protocol = observed.cinemaProtocol;
    if (healthy) {
      if(observed.version){profile.verified_creator_version=observed.version;profile.version_verified_at=now;}
      this.expireChannelNumbers(now);
      if (observed.inventory && !profile.listing_archived_at) {
        const assigned=new Map(this.assignedChannelNumbers(key).map(c=>[c.id,c.number]));
        observed.inventory=observed.inventory.map(c=>assigned.has(c.id)?{...c,number:assigned.get(c.id)}:c);
        for (const channel of observed.inventory) {
          this.sql.exec("UPDATE channel_number_activity SET last_online=? WHERE key=? AND channel_id=? AND number=?", now, key, channel.id, channelNumberKey(channel.number));
        }
        this.rememberLegacyNumbers(key, observed.inventory);
        if (this.sql.exec("SELECT 1 FROM managed_channel_numbers WHERE key=?", key).toArray().length) {
          const ids = new Set(this.sql.exec("SELECT channel_id FROM channel_numbers WHERE key=?", key).toArray().map(row => row.channel_id));
          profile.channel_inventory = observed.inventory.filter(channel => ids.has(channel.id));
        } else {
          profile.channel_inventory = observed.inventory;
        }
        profile.inventory_verified_at = now;
      }
      this.sql.exec("UPDATE studios SET due=?,seen=?,misses=0 WHERE key=?", now+120, now, key);
      this.sql.exec("UPDATE profiles SET profile=?,reachable=1,first_failure=0 WHERE key=?", JSON.stringify(profile), key);
    } else {
      this.sql.exec(`UPDATE studios SET due=?+MIN(21600,120*(1 << MIN(8,misses))),
        misses=MIN(9,misses+1) WHERE key=?`, now, key);
      this.sql.exec("UPDATE profiles SET profile=?,first_failure=CASE WHEN first_failure=0 THEN ? ELSE first_failure END WHERE key=?", JSON.stringify(profile), now, key);
    }
  }
}
