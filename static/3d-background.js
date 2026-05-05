// 3D Interactive Network Background using Three.js
document.addEventListener("DOMContentLoaded", () => {
    const canvas = document.createElement('canvas');
    canvas.id = 'bg-3d-canvas';
    document.body.insertBefore(canvas, document.body.firstChild);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 1000);
    const renderer = new THREE.WebGLRenderer({ canvas: canvas, alpha: true, antialias: true });
    
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2)); // optimize for performance

    camera.position.z = 400;

    // Create particles/nodes
    const particleCount = 250;
    const particlesGeometry = new THREE.BufferGeometry();
    const particlePositions = new Float32Array(particleCount * 3);
    const particleVelocities = [];

    const spread = 800;

    for (let i = 0; i < particleCount; i++) {
        const i3 = i * 3;
        particlePositions[i3] = (Math.random() - 0.5) * spread;
        particlePositions[i3 + 1] = (Math.random() - 0.5) * spread;
        particlePositions[i3 + 2] = (Math.random() - 0.5) * spread;

        particleVelocities.push({
            x: (Math.random() - 0.5) * 0.5,
            y: (Math.random() - 0.5) * 0.5,
            z: (Math.random() - 0.5) * 0.5
        });
    }

    particlesGeometry.setAttribute('position', new THREE.BufferAttribute(particlePositions, 3));

    // Particle material
    let baseColor = document.documentElement.getAttribute('data-theme') === 'dark' ? 0x2DD4BF : 0x0D9488;
    const pMaterial = new THREE.PointsMaterial({
        color: baseColor,
        size: 3,
        transparent: true,
        opacity: 0.8,
        blending: THREE.AdditiveBlending
    });

    const particlesMesh = new THREE.Points(particlesGeometry, pMaterial);
    scene.add(particlesMesh);

    // Create lines for the network
    const maxConnections = particleCount * 2;
    const linePositions = new Float32Array(maxConnections * 3 * 2);
    const lineGeometry = new THREE.BufferGeometry();
    lineGeometry.setAttribute('position', new THREE.BufferAttribute(linePositions, 3));
    
    const lineMaterial = new THREE.LineBasicMaterial({
        color: baseColor,
        transparent: true,
        opacity: 0.15,
        blending: THREE.AdditiveBlending
    });
    
    const linesMesh = new THREE.LineSegments(lineGeometry, lineMaterial);
    scene.add(linesMesh);

    // Mouse interaction setup
    const mouse = new THREE.Vector2();
    const raycaster = new THREE.Raycaster();
    const interactionPlane = new THREE.Plane(new THREE.Vector3(0, 0, 1), 0);
    let targetVec = new THREE.Vector3();

    document.addEventListener('mousemove', (event) => {
        mouse.x = (event.clientX / window.innerWidth) * 2 - 1;
        mouse.y = -(event.clientY / window.innerHeight) * 2 + 1;
        
        raycaster.setFromCamera(mouse, camera);
        raycaster.ray.intersectPlane(interactionPlane, targetVec);
    });

    // Theme observer
    const observer = new MutationObserver(() => {
        const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
        baseColor = isDark ? 0x2DD4BF : 0x0D9488;
        pMaterial.color.setHex(baseColor);
        lineMaterial.color.setHex(baseColor);
    });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

    const clock = new THREE.Clock();

    function animate() {
        requestAnimationFrame(animate);
        
        const positions = particlesGeometry.attributes.position.array;
        
        // Update particle positions
        for (let i = 0; i < particleCount; i++) {
            const i3 = i * 3;
            
            // Apply velocity
            positions[i3] += particleVelocities[i].x;
            positions[i3 + 1] += particleVelocities[i].y;
            positions[i3 + 2] += particleVelocities[i].z;

            // Bounce off boundaries
            if (Math.abs(positions[i3]) > spread/2) particleVelocities[i].x *= -1;
            if (Math.abs(positions[i3+1]) > spread/2) particleVelocities[i].y *= -1;
            if (Math.abs(positions[i3+2]) > spread/2) particleVelocities[i].z *= -1;
            
            // Mouse interaction: push particles away slightly
            const pVec = new THREE.Vector3(positions[i3], positions[i3+1], positions[i3+2]);
            const distToMouse = pVec.distanceTo(targetVec);
            
            if (distToMouse < 100) {
                const force = (100 - distToMouse) * 0.01;
                const dir = pVec.clone().sub(targetVec).normalize();
                positions[i3] += dir.x * force;
                positions[i3+1] += dir.y * force;
            }
        }
        
        particlesGeometry.attributes.position.needsUpdate = true;

        // Update lines between nearby particles
        let vertexPos = 0;
        let numConnected = 0;
        const lineDist = 100;
        
        for (let i = 0; i < particleCount; i++) {
            const i3 = i * 3;
            for (let j = i + 1; j < particleCount; j++) {
                const j3 = j * 3;
                const dx = positions[i3] - positions[j3];
                const dy = positions[i3 + 1] - positions[j3 + 1];
                const dz = positions[i3 + 2] - positions[j3 + 2];
                const distSq = dx*dx + dy*dy + dz*dz;
                
                if (distSq < lineDist * lineDist) {
                    linePositions[vertexPos++] = positions[i3];
                    linePositions[vertexPos++] = positions[i3 + 1];
                    linePositions[vertexPos++] = positions[i3 + 2];
                    
                    linePositions[vertexPos++] = positions[j3];
                    linePositions[vertexPos++] = positions[j3 + 1];
                    linePositions[vertexPos++] = positions[j3 + 2];
                    
                    numConnected++;
                    if (numConnected >= maxConnections) break;
                }
            }
            if (numConnected >= maxConnections) break;
        }
        
        lineGeometry.setDrawRange(0, numConnected * 2);
        lineGeometry.attributes.position.needsUpdate = true;

        // Slowly rotate scene
        scene.rotation.y += 0.001;
        scene.rotation.x += 0.0005;

        renderer.render(scene, camera);
    }

    animate();

    window.addEventListener('resize', () => {
        camera.aspect = window.innerWidth / window.innerHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(window.innerWidth, window.innerHeight);
    });
});
