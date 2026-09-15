Scene(\_test, { |scene|
	scene.state[\built] = true;
	scene.onEvent('/x/ping', { |args| scene.state[\ping] = args });
	scene.onUpdate { |p| scene.state[\p] = p };
})
