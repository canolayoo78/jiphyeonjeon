package com.ssafy.api.service;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.ssafy.api.request.UserRegisterPostReq;
import com.ssafy.api.request.UserUpdatePatchReq;
import com.ssafy.db.entity.Conference;
import com.ssafy.db.entity.User;
import com.ssafy.db.repository.ConferenceRepository;
import com.ssafy.db.repository.ConferenceHistoryRepository;
import com.ssafy.db.repository.UserRepository;
import com.ssafy.db.repository.UserRepositorySupport;
import com.ssafy.db.repository.UserConferenceRepository;

@Service("userService")
public class UserServiceImpl implements UserService {
    @Autowired
    UserRepository userRepository;

    @Autowired
    UserRepositorySupport userRepositorySupport;

    @Autowired
    ConferenceRepository conferenceRepository;

    @Autowired
    UserConferenceRepository userConferenceRepository;

    @Autowired
    ConferenceHistoryRepository conferenceHistoryRepository;

    @Autowired
    PasswordEncoder passwordEncoder;

    @Override
    @Transactional
    public User createUser(UserRegisterPostReq userRegisterInfo) {
        User user = new User();
        user.setDepartment(userRegisterInfo.getDepartment());
        user.setPosition(userRegisterInfo.getPosition());
        user.setName(userRegisterInfo.getName());
        user.setUserId(userRegisterInfo.getUserId());
        user.setPassword(passwordEncoder.encode(userRegisterInfo.getPassword()));
        return userRepository.save(user);
    }

    @Override
    @Transactional(readOnly = true)
    public User getUserByUserId(String userId) {
        return userRepositorySupport.findUserByUserId(userId).orElse(null);
    }

    @Override
    @Transactional(readOnly = true)
    public boolean existsByUserId(String userId) {
        return userRepositorySupport.findUserByUserId(userId).isPresent();
    }

    @Override
    @Transactional
    public User updateUser(String userId, UserUpdatePatchReq userUpdateInfo) {
        User user = getUserByUserId(userId);
        if (user == null) return null;
        user.setDepartment(userUpdateInfo.getDepartment());
        user.setPosition(userUpdateInfo.getPosition());
        user.setName(userUpdateInfo.getName());
        return userRepository.save(user);
    }

    @Override
    @Transactional
    public void deleteUser(String userId) {
        User user = getUserByUserId(userId);
        if (user != null) {
            for (Conference conference : conferenceRepository.findAll()) {
                if (conference.getOwnerId().equals(user.getId())) {
                    userConferenceRepository.deleteByConferenceId(conference.getId());
                    conferenceHistoryRepository.deleteByConferenceId(conference.getId());
                }
            }
            conferenceRepository.deleteByOwnerId(user.getId());
            userConferenceRepository.deleteByUserId(user.getId());
            conferenceHistoryRepository.deleteByUserId(user.getId());
            userRepository.delete(user);
        }
    }

    @Override
    @Transactional(readOnly = true)
    public User getUserById(Long userId) {
        return userRepository.findById(userId).orElse(null);
    }
}
