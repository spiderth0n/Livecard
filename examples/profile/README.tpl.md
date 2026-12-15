<h1 align="center">{{name}}</h1>
<p align="center">{{bio}}</p>

<p align="center">
  <img src="{{cards_path}}/stats.svg" alt="GitHub stats" />
  <img src="{{cards_path}}/languages.svg" alt="Top languages" />
</p>

### Projects

{{#each repos}}- [{{name}}]({{url}}) ({{language}}, ⭐ {{stars}}): {{description}}
{{/each}}

### Recent activity

{{recent_activity}}

{{#if posts}}
### Posts

{{latest_posts}}
{{/if}}

_Updated {{updated_at}}_
